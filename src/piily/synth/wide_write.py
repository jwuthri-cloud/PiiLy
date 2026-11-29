"""Write the documents of the wide generator with Claude and label them from their sheets.

    PYTHONPATH=src python -m piily.synth.wide_write --name wide_v1 --workers 8 [--limit 200]

Reads data/synth/<name>/sheets.jsonl and plan.json (python -m piily.synth.wide_sheets). The run starts only when the pool files of today
are those of the plan (check_pools). Steps for each sheet (wide_types.WideSheet):
1. Prompt: the sheet becomes the writer prompt (writer_prompt). An inserted value and a block are given as a mark only.
   On a layout with keys the prompt names the key language of the sheet (key_note, D18); a chat and a transcript get the speaker labels
   of the language of the document (layout_note), and a printed card or slip of the layout short_text the note of a printed label
   (PRINTED_CARD_NOTE: item S9 of batch 5); a document number in the place of its name is asked for without its naming word
   (decision D40 N2: is_in_place).
   The prompt names the pattern of every full date in digits of the sheet (date_note, lead decision D25), and on a layout of running
   text it gives no field label to copy (value_lines, D24). The one record of a table layout is the head of the document, and the
   writer writes the table (block_form, D23).
   The notes of the document type reach the writer without their sentences about labels (writer_notes). A template mark or a
   mask ({{name}}, [NAME], XXXX, [MASKED]) is asked for only in a document type that is a template or a redacted copy, in one
   style per document (lead decision D15: PLACEHOLDER_STYLES, placeholder_styles).
2. Write: one call to the writer model of the sheet, with a token limit that holds its thinking and a long answer (WRITE_TOKENS_LEAST).
   A refusal or a cut-off answer rejects the sheet.
3. Insert: code puts the text of each inserted value and block at its mark (insert). A multi-line text gets the
   indent of the line of its mark. A block goes in as it stands in the file of the writer (in_file): an XML block without
   its outer element (the element of the writer holds the fields), a JSON or XML block with the indentation unit of the
   file, and over several lines when the file has one field per line. A mark that is missing, stands twice or is unknown
   rejects the document.
   Two things that a writer often writes around a mark are taken out first: the header row of a block in the line
   above its mark, and the carrier of an inserted value around its mark ('"private_key": "' before and '"' after).
   A carrier that the writer wrote in part only (the key, another quote) rejects the document.
4. Label (label), by the rules of the module text of wide_types.py. A value that the sheet matches as placed
   occurrence and that has no carrier (a table cell "F") is labelled only where code put it: a search would label
   every such string. A piece of a value with a carrier has its label inside every copy of the whole text, also when the type is
   matched at every occurrence and a letter or a digit stands next to the piece (the bank codes in the header line of a SWIFT
   message, "{1:F01QWERUS33AXXX0000123456}": item M1 of batch 5; the card number and the expiry in the form of payment of a PNR,
   "CCVI4138074276006808/0929": item 5 of the final step). The title in the heading name of a case-law text is such a carrier with a
   label of its own: "ADVOCATE GENERAL" has its OCCUPATION span in each whole copy of "ADVOCATE GENERAL BELL" and nowhere else, and
   the surname keeps the rules of a piece in a carrier (item 6 of the final step: is_copy_only). One label per character: the
   longer span wins. In a German document a name of a person is
   also labelled before a genitive "s" ("Kaisers Ansprüche": the span is "Kaiser"), and the name of an
   organisation also with its adjectives inflected and its head noun in the genitive ("der Schweizerischen
   Volkspartei", "des Appellationsgerichts Basel-Stadt": the span is the name as written). Two names of one
   person that stand next to each other become one span ("Peppino Agnelli", "Moreno, Julia"). In a French document
   "M." before a surname is the title Monsieur and stays outside the span.
5. Checks by code (check_shape, check_placeholders, check_file, check_marks, check_blocks, check_labels,
   check_double_labels, cut_address, and after step 6 check_url_spans and check_addresses), each one a reject
   reason: no line breaks, a word of the prompt about labels ("look-alike"), too short (not for a sheet with a block:
   the block is the body of the document), a template mark that the prompt did not ask for, a JSON,
   XML or CSV file that does not parse (checked again after step 8), a mark of the sheet without its brackets (P1,
   B1) in the text, the header row of a block a second time, a placed value of a closed class outside its carrier,
   a value of a closed class in another written form without a label, a value glued to a word, a shortened name of
   a person of the sheet without a label, a required cue that is not near the value (same line; in a table the
   header above; in a dialogue the turn before; in code and markup the line above), a field label before the field
   label of a value ("Work history: Employment status: employed"), a cut address, a span of a web address with a scheme
   right before it or a path right after it, a valid IP address without a span (lead decision D17: also the address of
   a network range; not an address that the taxonomy never labels).
   Checks of round 4, each with a reject reason of its own: a sheet value right after its field label and a colon in running text,
   speech or a message (lead decision D24: check_form_cues; a sheet whose own text is such a field is rejected before the model call,
   check_sheet_cues); a log whose lines repeat a field that holds nothing, and a configuration file with a variable beside a secret in
   clear (D26: check_fillers); after step 8, two patterns of a full date in digits (D25: check_date_patterns). A date line in the head of
   the document is no form label (in_head).
   Checks of round 5: the cue of an HL7 message is a place, not words (hl7_cue_present); after step 7, a value of a closed class that a
   pattern finds outside the spans and outside the look-alikes of the sheet (check_closed_patterns: closed_patterns.py).
   Check of the final step (item 5): the line of the form of payment of a PNR ends after its last span (check_fop_lines).
   A naming word before a document number that the sheet gives in the place of its name is no reject (item S6 of batch 5): the row
   names the number (row["named_in_place"]: named_in_place), the document does not list the variation in meta["variations"], and
   the manifest counts the sheets with such a number, the accepted ones and those that show the variation ("in_place_numbers").
   A boundary of a value is a character that is no letter and no digit; a written line break or tab (the two characters
   "\n" of an iCalendar DESCRIPTION) before a value is a boundary too.
6. Other URLs (label_urls): every http, https or www URL that stands outside every span gets the class URL, and so
   does the public domain name in the Host header of an HTTP request. A URL that names no host has no label: its
   host is a never-labelled address, localhost or a variable (https://$HOST/api). A URL or a Host header that holds a name, a
   login or an e-mail address of a person of the sheet rejects the document; a URL that is made of texts of the sheet side
   by side does not.
7. Review: each reviewer model reports values of the closed classes that have no label (write.judge() decides; a
   report that adds only the carrier or the cue of a sheet value to a labelled string is covered), labelled
   names of persons inside the name of a thing ("Kanzlei Keller & Partner"; not the name of a case that the sheet gives in a
   citation: item 2 of the final step), an ordinary word of the sheet that
   the text uses as the name of a person, and a URL of step 6 that is more than a public address. One confirmed
   report rejects the document. Not confirmed: a full date reported as a date of birth, a card expiry or a partly masked
   value with no cue of that class near it, and the ordinary word of the sheet where it stands as that word (review).
8. Annotate (wide_annotate.annotate: the spans of the annotated classes, each with its entity type, and the sheet
   spans that the pass replaces by a longer span). A span of the annotator on a look-alike of the sheet rejects the
   document: the look-alike has no label by design, and such a span shows that the writer used it as a fact about a
   person. A span of the annotator of a closed class rejects it too: the sheet lists every value of a closed class.
   The document says for each span where it comes from (meta["span_sources"]) and where the strings without a label stand
   (meta["no_label"]: no_label): the look-alikes of its sheet and the plain cells of its blocks. A span on a part of a look-alike
   or on a plain cell rejects the document. Then post-process (wide_post.apply: the transforms of wide_post move the spans and
   the places of meta["no_label"] with the characters of the text).

A live smoke set (120 sheets, about 20 minutes with 8 workers):

    PYTHONPATH=src python -m piily.synth.wide_sheets --name wide_smoke --per-lang 20 --seed 11
    PYTHONPATH=src python -m piily.synth.wide_write --name wide_smoke --workers 8

Reject reasons are written as "<reason>: <detail>"; the manifest counts the part before the colon.

Output in data/synth/<name>/: generated.jsonl (one row per sheet: status, reason, the written text, the final
text and spans, the URLs that label_urls() labelled, the numbers in the place of their name that the text named, tokens by step,
reviewer reports, the answers of the annotator pass that could not be used), docs.jsonl (the accepted documents, types.Doc with the meta
fields of wide_types.py) and manifest.json (accept rate, rejects by reason, language, layout and writer, spans by
class and by entity type, tokens by step and model, with the tokens of the prompt cache: input_tokens counts only
the tokens that were not read from or written to the cache).
The run resumes: a sheet that has a row in generated.jsonl is not written again.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import functools
import hashlib
import io
import ipaddress
import json
import random
import re
import urllib.parse
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

import anthropic

from ..types import Doc, Span
from . import closed_patterns, date_shapes, makers, taxonomy, wide_annotate, wide_post, wide_render, wide_sheets
from .makers.common import ENGLISH, ISO_DATE_STYLE, field_labels, in_date_style
from .makers.registry_finance import SYNTAX_FILES
from .train_sheets import MONTHS, lines_for, load_pools
from .wide_types import ANNOTATOR_SOURCE, LABEL_SPACE, SHEET_SOURCE, SPAN_SOURCES, Block, Piece, PlainCell, SheetValue, WideSheet, placeholder, read_sheets
from .write import ALLOWED_MODELS, LANGUAGES, TEXT_SCHEMA, USAGE_KEYS, Rejected, call, fold, judge

ROOT = Path(__file__).resolve().parents[3]
REVIEWERS = sorted(ALLOWED_MODELS)  # each one checks every document
CLOSED_CLASSES = tuple(label_class.name for label_class in taxonomy.CLASSES if label_class.completion == "closed")
# The closed classes in plain words, for the writer (never invent one) and for the reviewers (report one without a label).
CLOSED_IN_WORDS = {
    "PERSON_NAME": "name of a person: full name, given name, surname, initials or nickname, also of a public or fictional person",
    "DATE_OF_BIRTH": "date of birth or year of birth",
    "EMAIL": "e-mail address, also of a company, a team or a sender",
    "PHONE": "phone or fax number",
    "STREET_ADDRESS": "street address, street name, house number, PO box, also of a company or a shop",
    "POSTAL_CODE": "postal code",
    "HEALTH_ID": "health insurance, patient, medical record or visit number, accession, specimen or order number of a laboratory, prescription number, "
                 "imaging-study or vaccination-certificate number, prior-authorisation or referral number, the id of a patient in a path or a reference "
                 "(Patient/...), account number of a patient on a bill, donor-register or transplant-list number, number of a disability card or badge",
    "PASSPORT_NUMBER": "passport number or machine-readable zone",
    "DRIVING_LICENCE_NUMBER": "driving licence number",
    "RESIDENCE_PERMIT": "visa, residence-permit or immigration-file number",
    "PROFESSIONAL_LICENCE": "registration or licence number of a professional",
    "VEHICLE_ID": "number plate, vehicle identification number or registration-document number",
    "CUSTOMER_ID": "customer, member, subscriber, policy, account or user number, also the key of a row in a table of persons when its column or field "
                   "names the person (id_cliente, customer_id, user_id, member_no), and the UUID or the hash of the record or the account of one person in "
                   "a field or a path that names the person (user_id=..., /members/...)",
    "EMPLOYEE_STUDENT_ID": "employee, staff, student or pupil number",
    "PROPERTY_ID": "meter, supply-point, land-parcel or title number, pet microchip number",
    "BANK_ACCOUNT": "bank account number or IBAN, number of a loan, a mortgage or a credit agreement",
    "BANK_ROUTING_CODE": "bank code: BIC, sort code, routing number",
    "PAYMENT_CARD": "payment card number",
    "CARD_SECURITY_CODE": "card security code",
    "CARD_EXPIRY": "card expiry date, also as a month field and a year field",
    "CRYPTO_WALLET": "address of a crypto wallet",
    "USERNAME": "login, account name or handle of a person",
    "PROFILE_URL": "link to the profile or the page of one person",
    "IP_ADDRESS": "IP address, also the address of a network range (10.8.0.0/16: the address without the prefix length)",
    "DEVICE_ID": "MAC address, IMEI, SIM number, serial number or asset tag of one device, unique device identifier (UDI) of the device of one patient",
    "ONLINE_ID": "cookie, advertising or installation id",
    "GEO_COORDINATES": "precise GPS coordinates (degrees with minutes, or decimal degrees with three or more decimal places), also in a GPX or KML file",
    "PASSWORD": "password or passphrase, the Base64 of a login and its password after 'Authorization: Basic' or in an auth field",
    "PIN_OR_CODE": "PIN, one-time code, door or access code, access or security code of 8 to 12 digits, pairing or setup code of a device",
    "API_KEY_TOKEN": "API key, access or session token, licence key, client secret of an application, token of an identity provider or of a secret manager",
    "PRIVATE_KEY": "private key or seed phrase, seed of a one-time-password generator (TOTP), master or unseal key of a secret store",
    "URL": "web address or domain name",
    "COMPANY_ID": "company-register, company-tax or VAT number",
    "REFERENCE_NUMBER": "order, invoice, ticket, tracking or payment reference, booking of a restaurant, a doctor or an event",
    "CASE_NUMBER": "case, file, claim or deed number, number of a court case that a legal text cites (C-209/03); not an ECLI code, and not the number of a "
                   "paragraph, an article or a law",
    "HOSTNAME": "name of a computer, an internal server or a Wi-Fi network",
    "PARTIAL_IDENTIFIER": "partly masked number or address (**** 4417, j***@example.org)",
    "MEDICAL_CODE": "code of a clinical coding system in the record of a person: ICD, ATC, LOINC, OPS, CCAM, CPT",
    "BIOMETRIC_ID": "id of a fingerprint, face, iris or voice template, number of a fingerprint or DNA file, DNA profile",
    "NATIONAL_ID": "identity-card, population-register, voter or civil-record number of a person",
    "TAX_ID": "tax number of a person",
    "SOCIAL_SECURITY_NUMBER": "social security, national insurance or pension insurance number",
    "TRAVEL_BOOKING_REFERENCE": "booking reference of a flight, a train, a bus, a hotel or a rental car, e-ticket number",
}
if tuple(CLOSED_IN_WORDS) != CLOSED_CLASSES:
    raise ValueError("CLOSED_IN_WORDS must name the closed classes of taxonomy.CLASSES, in their order")

# How a real document of each layout looks, for the writer.
LAYOUT_NOTES = {
    "prose": "running text in paragraphs with a blank line between them; a heading only where this kind of document has one. Nobody writes a field label "
             "in running text ('Web address: ...', 'Date of issue: ...'): a value stands in a sentence",
    "letter": "a letter: sender block, place and date, recipient block, subject line, salutation, body paragraphs, closing and signature, each on its own lines. "
              "A person without a name on the sheet is addressed and signs by function (Dear customer, The claims team)",
    "email": "an e-mail: the header lines of a mail program in the words of the language of the document (From, To, Date, Subject in an English mail; De, À, "
             "Date, Objet in a French one; never English header words in a mail of another language), the body, a signature block; a quoted earlier "
             "message where it fits. From and To hold a name or an address of the sheet, or a role or an organisation name with no address. The greeting and "
             "the signature name a person only as the PERSONS line allows; a person without a name signs with the role or the team",
    "chat": "a chat or messenger export: one message per line with the sender and the time as the app writes them; short informal messages. The sender of a "
            "message is a name that the PERSONS line allows, or else what an app shows for a contact without a saved name or a role ({me}, {you}, {support}, "
            "{agent} 2, {unknown}{only}); never a name that you invent, also not for a person who is only spoken about. Nobody types a "
            "field label in a message ('Ticket number: ...'): a value stands in a sentence or alone",
    "transcript": "a transcript of speech in spoken style: one turn per line, each with a speaker label that is a role ({agent}, {caller}{only}); a "
                  "voicemail, a dictation or a voice note has one speaker and is no dialogue: a head line (who speaks, when), then the speech in short "
                  "paragraphs on their own lines. A speaker says a name only as the PERSONS line allows and never "
                  "spells a name, a plate or a number letter by letter or with a spelling alphabet. Nobody says a field label aloud ('Invoice number: ...'): "
                  "a value is said in a sentence",
    "form": "a filled form: the head of the form (the body that issues it, its title), section headings, one 'Field name: value' per line, tick boxes, some "
            "fields left empty. Every field belongs to this form: no field twice, no second way of writing the field names. The field for the name of a "
            "person who has no name on the sheet stays empty",
    "key_value": "a record of 'key: value' or 'key = value' lines, one per line, with the same separator and the same way of writing the keys in every line",
    "table": "a document with a table as plain text: first the lines that such a document has above its table (who issues it, what it lists, the period or the "
             "date), then the table (a header row, one row per record or position, three rows or more, the same column separator in every row; never a "
             "box of 'Field | Value' rows), then what stands below it (a total, a legend, a note)",
    "csv": "CSV: a header line, then one record per line with the same delimiter, quotes where a field needs them; no title line, no total line and no remark",
    "json": "valid JSON, pretty-printed with one key per line",
    "xml": "well-formed XML, one element per line, indented",
    "markup": "markup source (HTML, Markdown, wiki text or LaTeX) with its tags or marks, on several lines as an editor saves it: one block element, one "
              "heading or one paragraph per line, never the whole source on one line",
    "code": "source code of one programming language, with comments and string literals; it must read as code that runs",
    "config": "a configuration file in one syntax from the first line to the last (INI, YAML, .env, properties or TOML), with comments in the comment sign of "
              "that syntax, one setting per line, every key in the same case and the same language. A setting that needs an address, a host, a login or "
              "a secret that the sheet does not give is left out. The file shows its values in one way: a file with a value of the sheet in clear holds no "
              "variable (${DB_HOST}), and a key stands once",
    "log": "log lines: one event per line, each with a timestamp, a level and a component, in the fixed format of one logging system; every line has the same "
           "fields in the same order. Take a format whose fields the sheet can fill. The lines show the hosts, the logins and the addresses of the sheet, each "
           "one on the lines of its events. A field for a host, an address, a user, a session, a token or a device id that the sheet cannot fill is no "
           "field of this log: leave it out of every line, and never fill it with localhost, 127.0.0.1 or '-' on line after line (no 'host=localhost "
           "user=- session=-'). An event is told apart by its time, its process or thread number or a UUID request id: "
           "no ticket, batch, job or order number of your own. A text of the sheet stands in a line as the logging system writes it (key=value in the "
           "message, a quoted string): never as a field label in words on a line of its own",
    "fixed_width": "the lines of one message or file format, in the syntax that the kind of document names (HL7 segments, SWIFT tags, vCard or iCalendar "
                   "properties, records with columns of a fixed width): one segment, tag, property or record per line. Only the segments, tags and properties "
                   "that this format has, with the names and the codes of the format: never a form label and never a key of your own in snake_case or camelCase "
                   "('travel_date 2026-10-24', 'X-created_at', 'FTX+AAO+++order_number:...'). A text of the sheet keeps the tag, the segment or the "
                   "property that the sheet gives for it. A text that the format has no field for stands in its free-text or remark field as plain "
                   "words, without a label",
    "short_text": "one short message: an SMS, a note, a search query or a comment field; no heading and no field label ('Booking number: ...'): a value "
                  "stands in a sentence or alone",
    "ocr_scan": "the text of a scanned paper document as OCR gives it: the lines of the page in reading order, with letterhead, stamps and field labels",
    "prompt": "what a user types to an AI assistant: a request, often with pasted material below it. The user writes sentences: a value of the sheet "
              "stands in a sentence or alone on its line, never after a field label with a colon ('Date of issue: ...')",
    "diff": "a unified diff: file header lines, @@ hunk lines, then lines that start with '+', '-' or a space",
    "pdf_text": "the text layer of a PDF: page header and footer lines, short lines as on the page",
    "subtitle": "a subtitle file: a cue number, a time line, then one or two short lines of speech, a blank line between cues. A caption shows what "
                "is said: a value is said in a sentence, never after a field label with a colon ('Website: ...')",
    "payload": "a machine payload as it is sent: an HTTP request or response with header lines and body, or one message of a protocol. Only header lines that "
               "the protocol has. The Host header of a request holds a domain of the sheet; when the sheet gives none, the public domain of the organisation "
               "(never a name that ends in .local, .internal, .corp or .lan). A text of the sheet stands in the path, the query, a header of the protocol or the "
               "body, where a client or a server really sends that kind of information. No Referer, Origin or Location header, no link and no message, order "
               "or transaction reference unless the sheet gives that value: leave the header or the field out",
}
if tuple(LAYOUT_NOTES) != taxonomy.LAYOUTS:
    raise ValueError("LAYOUT_NOTES must describe the layouts of taxonomy.LAYOUTS, in their order")
# The layout of a short text that is rows of a printed text (wide_sheets.PRINTED_ROWS: a footnote, a heading and a numbered paragraph of
# a court text). The note of short_text says "an SMS ... no heading", and the notes of that document type ask a heading row (review of wave 3).
PRINTED_ROWS_NOTE = ("rows cut from a printed text, each row on its own line and written as that text prints it (the notes below say which rows); no "
                     "message of a person, no greeting and no field label ('Case number: ...'): a value stands in its row as the printed text has it")
# The layout of a short text that is a printed card or slip (wide_sheets.PRINTED_CARDS: the label of a pharmacy, the receipt of a card
# payment, a shipping label). The note of short_text says "one short message: an SMS, a note": 2 of 16 pharmacy labels of pilot 5 were
# dictated speech or a pick-up message. A sheet value after its label and a colon is a reject on this layout (check_form_cues).
PRINTED_CARD_NOTE = ("the lines that a shop, a pharmacy or a carrier prints on a label, a slip or a receipt: short lines, each on its own line, in the "
                     "terse words of such a print; no message of a person, no greeting, no speech and no field label with a colon ('Card number: ...'): a "
                     "value stands in its printed line, alone or in the few words that such a print puts around it")
# The speaker and sender labels of a chat and a transcript, by language: an agent, a caller, the owner of the phone, the other side, a support
# team, a contact without a saved name. The notes of these two layouts take their examples from here (layout_note): 6 of 19 chats and
# transcripts of another language of pilot 4 had English labels ("Agent:" and "Caller:" on every turn of a Spanish call, "Me:" in a French chat).
SPEAKER_WORDS = {
    "en": ("Agent", "Caller", "Me", "You", "Support", "Unknown contact"),
    "fr": ("Conseiller", "Client", "Moi", "Vous", "Assistance", "Contact inconnu"),
    "es": ("Agente", "Cliente", "Yo", "Tú", "Soporte", "Contacto desconocido"),
    "de": ("Berater", "Anrufer", "Ich", "Du", "Support", "Unbekannter Kontakt"),
    "it": ("Operatore", "Cliente", "Io", "Tu", "Assistenza", "Contatto sconosciuto"),
    "pt": ("Atendente", "Cliente", "Eu", "Tu", "Suporte", "Contacto desconhecido"),
}
if set(SPEAKER_WORDS) != set(LANGUAGES):
    raise ValueError("SPEAKER_WORDS must give the speaker labels of the six languages")
ONLY_THE_LANGUAGE = ": never an English label in a document of another language"
MIXED_VARIATION = "mixed_languages"  # a document of two or three languages: its speaker labels keep the free choice
# Layouts in which the writer adds keys, tags or column names of its own: the prompt names the key language of the sheet (key_note; lead decision
# D18). In pilot 4, 5 of 163 structured documents of another language held keys of two languages, the second from the keys of the writer.
KEY_LAYOUTS = frozenset({"key_value", "config", "json", "xml", "csv", "payload", "code", "log"})
if not KEY_LAYOUTS <= set(taxonomy.LAYOUTS):
    raise ValueError("KEY_LAYOUTS must name layouts of taxonomy.LAYOUTS")
# Layouts whose length is asked for and checked in words. The other layouts are counted in lines.
WORD_LAYOUTS = frozenset({"prose", "letter", "email", "chat", "transcript", "short_text", "ocr_scan", "prompt", "pdf_text", "subtitle", "markup"})
# Layouts that a real document may write as one paragraph. In the other layouts a text of 40 words has line breaks.
PARAGRAPH_LAYOUTS = frozenset({"prose", "short_text", "prompt"})
# Layouts where the cue of a value may stand in the header row above it.
HEADER_LAYOUTS = frozenset({"table", "csv", "fixed_width"})
# Layouts of turns: the cue of a value may stand in the line before it (the question that the value answers).
DIALOGUE_LAYOUTS = frozenset({"chat", "transcript", "subtitle"})
# Layouts where the cue of a value may stand in the line directly above it: a comment line above an assignment, an HTML label above
# its input, the header of a printed data frame above its first row.
LINE_ABOVE_LAYOUTS = frozenset({"code", "markup"})
# Layouts of blocks whose first line is a header row when it holds no value.
HEADER_BLOCKS = frozenset({"table", "csv", "fixed_width"})
# Layouts of a data file: the whole document must parse (check_file).
FILE_LAYOUTS = frozenset({"json", "xml", "csv"})
DELIMITERS = {",": "a comma", ";": "a semicolon", "\t": "a tab", "|": "the character |"}  # of a CSV file, for the writer
SAMPLE_LENGTH = 100  # characters of the line of a block that the writer sees as the model of its own lines (block_sample)
TREE_BLOCKS = frozenset({"json", "xml"})  # blocks whose lines code may indent anew: white space between two tokens has no meaning there
OUTER_ELEMENT = re.compile(r"<([^\s<>/]+)>\n?(.*?)\n?</\1>", re.DOTALL)  # an XML block: its outer element without attributes, and the content
CHILD_ELEMENT = re.compile(r"\s*<[^!/?]")  # the content of an element starts with a child element (not with text, CDATA or a comment)
XML_TOKEN = re.compile(r"<!\[CDATA\[.*?\]\]>|<[^>]*>|[^<]+", re.DOTALL)  # a CDATA section, a tag, or text
OPENING_TAG = re.compile(r"<[^/!?][^<>]*(?<!/)>")  # a line that opens an element and does not close it
# Blocks that write keys, and how a key shows its case. The prompt names the case of the keys of a block (key_case): the writers of
# pilot 2 wrote snake-case keys around camel-case blocks.
KEYED_BLOCKS = frozenset({"json", "xml", "config", "key_value", "payload"})
FIELD_BLOCKS = frozenset({"form", "key_value", "config"})  # blocks of field lines: the writer writes more such lines around them
XML_PREFIX = re.compile(r"</?([A-Za-z_][\w.-]*):")  # the namespace prefix of an element name
BLOCK_KEY = re.compile(r"(?:^|[{,<\s\"'])([A-Za-z][\w-]*)(?=[\"']?\s*[:=>])", re.MULTILINE)
KEY_CASES = (
    ("camelCase", re.compile(r"[a-z][a-z0-9]*(?:[A-Z][a-z0-9]*)+")), ("PascalCase", re.compile(r"(?:[A-Z][a-z0-9]+){2,}")),
    ("snake_case", re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)+")), ("kebab-case", re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)+")),
    ("UPPER_CASE", re.compile(r"[A-Z0-9]+(?:_[A-Z0-9]+)+")),
)
# Words of the prompt that speak about labels: a document that holds one repeats the task.
PROMPT_WORDS = re.compile(r"look-?alikes?", re.IGNORECASE)
# Writer variations whose taxonomy description speaks about labels and names values that a writer must not invent: what the writer is told instead.
WRITER_WORDING = {
    "clinical_or_trade_shorthand": "Shorthand of a profession in the words around the values: '67 y/o M', 'pt.', 'c/o', 'DOB', 'geb.', 'n.', 'RDV', 'Tel.'. "
                                   "Never initials or another short form in place of a name.",
    "name_inside_a_thing": "The document names one school, hospital, foundation, prize, airport or stadium that carries the full name of a historic or invented "
                           "person who is not a person of this document (lycée Jean-Moulin, Aeropuerto Adolfo Suárez). Never a street or a square (a part of an "
                           "address), and never the name of a person of the sheet.",
    "table_without_header": "The table of this document has no header row: only what stands in a column says what the column holds. The numbers of the sheet "
                            "that have no cue (the number of a card, an account, an identity or a tax document) stand in the cells of its rows, with no "
                            "label and no naming word beside them. A value whose line under VALUES asks for a cue stands outside the table, in the "
                            "lines above or below it.",
    wide_sheets.IN_PLACE_VARIATION: "A person writes the number of a card or of an identity document where the sentence would name the document: write the value "
                                    "where the sentence would name the document of the person, without the word for it: 'send a copy of your <value>', "
                                    "'I entered <value> and it was declined'. The lines under VALUES say for which values; every other value keeps its "
                                    "usual words.",
}
if any(variation not in taxonomy.VARIATION or taxonomy.VARIATION[variation].stage != "writer" for variation in WRITER_WORDING):
    raise ValueError("WRITER_WORDING must name writer variations of taxonomy.VARIATIONS")
LOWER_CASE_VARIATION = "speech_recognition_style"  # the writer writes names of persons without capitals
# Lead decision D15: a template mark or a mask ({{x}}, [NAME], XXXX, [MASKED]) stands only in a document type that is a template or a redacted
# copy, and in one style per document. Pilot 2 gave the two variations to every document type: 80 of 111 such documents held a mark,
# 36 of them in two to four styles; of 992 documents without the variations, none held one. So the document type alone decides
# (placeholder_features): variation -> document type -> the styles of its marks, of which code draws one for each sheet.
TEMPLATE_MARKS = ("{{first_name}}, {{order_id}}", "[NAME], [ORDER_ID]", "<name>, <order number>", "XXXX")
PLACEHOLDER_STYLES = {
    "placeholder_or_dummy": {
        "support_reply_template": TEMPLATE_MARKS, "assistant_form_letter_request": TEMPLATE_MARKS, "llm_prompt_file_diff": TEMPLATE_MARKS[:3],
    },
    "already_redacted_text": {
        "devops_ci_log": ("***",), "security_whois_record": ("REDACTED FOR PRIVACY",), "security_dlp_alert": ("[MASKED]", "[REDACTED]", "***"),
    },
}
PLACEHOLDER_WORDING = {
    "placeholder_or_dummy": "A template that was not filled in: where the sheet gives no value, a field or a sentence holds a template mark in place of the value. "
                            "Every mark of this document has the same style: {style}. Use no other style of marks.",
    "already_redacted_text": "Text that a tool has masked before: where the sheet gives no value, a mask stands in place of the whole value. Every mask of this "
                             "document is written the same way: {style}. Never write a partly masked number or address (0176 *** 3321). The text around a mask "
                             "stays natural.",
}
if set(PLACEHOLDER_STYLES) != set(PLACEHOLDER_WORDING) or any(
        variation not in taxonomy.VARIATION or taxonomy.VARIATION[variation].stage != "writer" or set(types) - set(taxonomy.DOCUMENT)
        for variation, types in PLACEHOLDER_STYLES.items()):
    raise ValueError("PLACEHOLDER_STYLES must name writer variations of taxonomy.VARIATIONS and document types of taxonomy.DOCUMENT_TYPES")
# A template mark that code can tell from the syntax of a document: {{name}}, a run of X, <NAME>. In the layouts of PLACEHOLDER_LAYOUTS a
# document that holds one in a style that the prompt did not ask for is rejected (check_placeholders). Not checked: a file of a syntax
# that has such signs itself (a template language in code or a configuration file, tags in markup), and [NAME] and ***, which are
# also a log level, a heading or a rule line.
PLACEHOLDER_SHAPES = {"{{": re.compile(r"\{\{\s*[\w.]+\s*\}\}"), "X": re.compile(r"(?<![\w*-])X{4,}(?![\w*-])"), "<": re.compile(r"<[A-Z][A-Z_]{2,}>")}
PLACEHOLDER_LAYOUTS = frozenset({"prose", "letter", "email", "chat", "transcript", "form", "key_value", "table", "short_text", "ocr_scan", "pdf_text", "subtitle"})
# The notes of a document type (taxonomy.DocumentType.notes) are written for the people who build the label space: 137 of 564 speak about
# labels ("look-alike", "negative", "is labelled", a class name), and a writer copied such words into the document. writer_notes() gives
# the writer only the sentences that do not speak about labels (LABEL_TALK). A list of things without a label ("Look-alikes: bet ids,
# parcel numbers") goes too: the writer invented such numbers and a reviewer reported them as values of a closed class (live check of
# round 3: 2 of 11 "unlabelled value" rejects). The sheet gives the look-alikes of a document under ITEMS WITHOUT A LABEL.
_CLASS_WORDS = "|".join(label_class.name for label_class in taxonomy.CLASSES if len(label_class.name) > 3)  # not URL and AGE: also words of a note
LABEL_TALK = re.compile(
    r"\b(?:un)?labelled\b|\b(?:[Nn]o|not a|[A-Z_]{3,}) labels?\b|\bis a label\b|\blabels? from\b|\b(?:no span|the spans)\b|\bannotator\b|\bdetector\b"
    r"|\b[Vv]ariations?\b|\bpool (?:given )?names?\b|\bcontext values?\b|(?i:\bnegatives?\b|\blook-?alikes?\b)|\brule \d|\b(?:is|are) (?:URL|AGE)\b"
    rf"|\b(?:(?:{_CLASS_WORDS})(?!,| fields| properties)|[A-Z]{{3,}}(?:_[A-Z]+)+|{'|'.join(taxonomy.VARIATION)})\b")  # not "TEL, EMAIL, ADR properties" of a vCard
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[^a-z])")

WRITER_SYSTEM = f"""You produce training documents for a tool that detects personal data in text. Everything is fictional. You receive a sheet and write one document around it. Two things decide if the document can be used, and it needs both. First, the texts of the sheet stand in it exactly as given, all of them, and it holds no personal value that the sheet does not give: the labels are made by finding the texts of the sheet in your document, and a document that lacks one text, changes one character or adds a name or a number of its own is thrown away. Second, it reads like one real document of its kind. Realism decides where and how the texts stand. It is never a reason to leave a text out, to change it, or to add a name, a number or an address.

The document:
- Settle what this document is before you write: who wrote or produced it, for whom and on what occasion (Kind of document, Topic, Date). Then write that document as its real author or system would: its real layout (the Layout line), its usual parts in their usual order, its usual tone. A text message is terse, an official letter is formal, a clinical note is telegraphic, a log or a data file has no sentences. Do not narrate, explain or sum up the document, and speak to no reader that the real document would not have.
- The document has the voice of its kind: a CV is written by the candidate, in note form and without "he" or "she"; a laboratory or pathology report states findings and is no letter; a certificate certifies and tells no story. When the Topic line names a situation and a register, they are the background of the document. They never change what kind of document it is: a kind that cannot hold the situation (a CV, a certificate, a report of findings, a list, a data file) leaves it out.
- The document says nothing about what it does not hold and nothing about the sheet: no sentence, note or field that says that a name, a number or the data of another person is left out, withheld, not given or not part of the record. What the sheet does not give is simply not there.
- Every text of the sheet stands where this author has a reason to give it: in the field, the header line, the letterhead or the sentence where such a document carries that kind of information. Never write a sentence or a field whose only purpose is to hold a text of the sheet, and never invent a fact that only ties it to the topic (no "Service address: service was provided at ...", no "the box has 8.6 m of cable" in a voicemail). A text that the topic does not call for still has its place: where real documents carry side information, such as a letterhead or a footer, a reference line, a contact line, a list of enclosures, a quoted earlier message, a remark field. The one exception is a text that the sheet marks "You may leave it out": leave that one out when the document has no natural place for it. A text without a natural place stands once, where it does the least harm (a header, a reference line, a remark field), and never in a sentence that explains it.
- A real document of this kind may hold more people, numbers and addresses than the sheet gives (the members of a committee, the lawyer of a firm, the address of a server). Yours does not: it speaks of them by role or function, or leaves the field empty.
- The facts of the document agree with each other and with the sheet: the ages and the roles under PERSONS, the date of the document, the places. Do not add a job, an age, a place or an event that does not fit them.
- The document is of one piece: one form of address, one date format, one way of writing field names and keys (the same case and the same language in every key of a file), one syntax in a file, from the first line to the last. The same field of the same person does not stand twice (two persons each have their own fields), and a value that stands inside a block is not written again in a field or a line of yours.

Rules about values:
1. Every text under VALUES stands in the document at least once, exactly as given: every character, space, capital letter, accent and punctuation mark. Do not reformat, translate, shorten, correct or spell it out, and do not split it over lines or messages, even when the rest of the document is sloppy. A date of the sheet stands alone: add no clock time right after it ("09/11/2022, 13:04"); a time that the document needs stands in another place.
2. Some texts are a short phrase or a field with the value inside ("CVV 482", "de nationalité belge"). Copy the whole phrase and build your sentence or your field around it. The sheet names the bare value of such a phrase: write it nowhere else in the document. Give a phrase a place where its grammar fits: a phrase about a person ("she suffers from bursitis") is said or written about that person, never by that person, and a phrase that is a field ("Status: single") stands as a line of its own, never inside a sentence.
3. A value with a cue needs it: the cue word or field label stands in the same line, the same field or the same sentence as the value (in a table: in the header of its column; in a dialogue: in the same turn or in the question of the turn before; in code or markup: in the same line or in the line directly above). A cue is a field label. In a field, a header or a table it stands once, as the label of its value: never put a label of your own before it ("Work history: Employment status: employed" is wrong; "Employment status: employed" is right). In a sentence, in a message and in speech nobody says a field label: there the words of the cue stand as ordinary words in the grammar of the sentence ("my memorable word is ...", never "Memorable word: ..."). Introduce every other value the way this kind of document does, so that a reader sees what it is. A date of birth is always presented as a birth date; every other date gets its own words (hired on, issued on, valid until) and is never called a birth date.
4. A value or a block that is given as a mark ({placeholder("V3")}, {placeholder("B1")}) is put in by a program after you. Write the mark exactly once, at the place where the content stands: for a text of several lines alone on its line; for a text on one line where the whole text starts. When the line of the value shows what the program writes around the value (a key, quotes, a command), the mark stands for all of that: write no key, no quote and no command of your own around the mark. The line of a block under BLOCKS says what the block is and where its mark stands: follow it. Write nothing of the content yourself: no header row, no title row and no row of a block. The lines that you write around a block have the syntax and the style of the block: the same separator, the same quotes, the same case and the same language of the keys. You do not see the content of a block: state no count and no total of its rows, and refer to no column, code or legend of it. A block holds values of the sheet and nothing else; the rest of the document is yours. A statement still has its positions with amounts, a form its other sections, a file its other keys: a document is never a title, a block and a closing line. Use no mark that the sheet does not give, and never name a mark in a sentence or a note (no "see B1").
5. PERSONS lists every person of the document by role; P1, P2 are marks of the sheet and never stand in the document. The line of a person says how the document may name that person: with the listed name texts and with no other form. A name is used only as a name: never as a login, a password, a file name or the name of a device. A shorter or other form of a name (the given name alone, the surname alone, a title with the surname, initials, a nickname) is allowed only when the line lists it; else write the name again as given or use the role (the patient, she). Never list or explain the forms. A person with no name to write has no name anywhere in the document, also not in a greeting, a signature, a header or a speaker label. In running text speak of that person by the role, in the ordinary words of the language of the document (la paciente, der Fahrer; never the English words of the PERSONS line in a document of another language). In a form, a record or a data file the field for the name of that person stays empty or is left out: a role is never the value of a name field (no "Patient: the expectant mother", no "driver": "the driver of the round"). A letter or a mail from that person ends with the function or the department alone (Customer service, The ward team); a speaker label or a chat sender is a short role in the words of the language of the document (the Layout line gives them). Never invent a name, initials or a nickname for that person. In a formal document (a letter of an office, a report, a contract, a certificate, a court text) a person with a name is named by the full name, or by a title with the surname when the line lists that form: the given name alone only in private or informal writing. Write a name with the capitals of the sheet. Never put the name of a person of the sheet into the name of a company, a street, a school or a product (no "Kanzlei Keller & Partner", no "Cabinet Martin").
6. Texts under ITEMS WITHOUT A LABEL are ordinary items of the document (an order number, a build number, a sample value, a measure). Each one is a fact about a thing, a process or the organisation and never about a person: not the weight, the height, the result, the phone number or the file number of someone. Write each one at least once, exactly as given, as what its line says. An item that is an ordinary word that is also a name (rose, Olive, May) stands in the document as that ordinary word only (the flower, the fruit, the month): never as the name of a person, an animal, a company, a product or any other thing. A word that is given with a capital letter starts a sentence or a heading. Such a word is used only when a sentence that the document has anyway holds it in its ordinary meaning: never add a sentence, a detail or a comparison for it (no "the ivy on the back wall", no "quiet as a fox"); else leave it out. Every other item stands where this kind of document shows such a thing (a reference line, a footer, a row, a technical field): never explain an item, and never say that it is a sample.
7. These kinds of values come only from the sheet. Never invent one, not even for a company, a shop or an office:
{chr(10).join(f"   - {words}" for words in CLOSED_IN_WORDS.values())}
   Where a real document of this kind would show such a value and the sheet gives none (the name of the doctor who signs, the e-mail address of the sender, a ticket number, the name of a server, the expiry date of a card), leave the field out, leave it empty or use general words. Never fill it with an invented value. In a log, a configuration file, code, a diff or a payload this holds for every IP address, host name, login, key, token, session and device id: the file shows the ones of the sheet, and a line, a field or a setting that would need another one is left out. Only where the syntax cannot do without the field (the client address of an access-log line, the host of a connection string) write the loopback address 127.0.0.1, localhost or "-", and never on line after line: a log with "host=localhost user=-" on every line is no real log. A file that shows a value of the sheet in clear holds no variable in place of another value (no ${{DB_USER}} beside a clear password, no ${{DEVICE_HOSTNAME}} in the dump of a running device); only a template or an example file, in which every secret is a variable, holds variables. A network range that the sheet does not give (10.0.0.0/8, 100.64.0.0/10) is an invented address too: leave its line out. A file of a fixed syntax (a reservation record, an iCalendar or vCard file, an ISO 20022, SWIFT, EDIFACT, HL7 or GEDCOM message) keeps the tags that the sheet gives, and every line of yours has a tag or a code of the same syntax. Four numbers with dots read as an IP address: a version number of yours has at most three parts (2.4.1). A web address or a domain of the sheet stands as given: never put "https://", "www.", a path, a query or a file name around it, and build no other link or mailbox from it. A map or track file (GPX, KML) shows no position that the sheet does not give, also no rounded one. A table or an SQL dump of persons has no column that names the person by a number (id_cliente, user_id) unless the sheet gives that number; a bare id or a row number is allowed. Speak of any other person by role (my manager, the technician, the patient's daughter) and of any other contact in general words (by phone, on our website, at the front desk). An address is complete as given: never add a town, a postal code or a country to it. In e-mail headers write a name or an address only when VALUES gives it; name every other sender or receiver by role or as an organisation.
8. Invent everything else freely where this kind of document calls for it: names of companies, authorities, towns, regions and countries (without street or postal code), dates that are not birth dates, clock times, prices and amounts, quantities, products, and facts about the persons of the document such as job, family or health, as far as they fit the sheet. A health fact of yours stands in words: a code of a clinical coding system (ICD, ATC, LOINC, OPS, CCAM, CPT) is a value of rule 7 and comes only from the sheet. In a legal text the numbers of paragraphs, footnotes, pages, articles, directives, regulations and laws are yours too; the number of a court case is a value of rule 7 and comes only from the sheet.

Rules about the form:
- Write in the requested language as a native writer from the requested country. Field names, headers and cue words are in the language of the document, except where real documents of this kind use English (code, logs, configuration, protocol fields).
- In structured kinds, put each value in the field where it would really be.
- A document whose layout is JSON, XML or CSV is that data file and nothing else: no sentence, title or note outside its syntax. With the blocks put in, the file must parse as a whole: JSON as one value (as JSON Lines when the line of a block says so), XML with one root element, CSV with the same number of columns in every row. What does not fit the structure stands under a key or an element of its own, or in a comment of the format (XML: <!-- ... -->); JSON has no comments.
- Use real line breaks as the document would have them: one field per line, one log line per line, one chat turn per line, a blank line between paragraphs. Never put a document of several lines on one line and never write " | " in place of a line break.
- The document is written at the given date; use it where the document shows its own date.
- Keep to the requested length; a long text must really be that long: a text under two thirds of the requested length cannot be used. Reach it with more of what this kind of document holds (more entries, line items, clauses, turns, sections of the same kind), not with explanations. The rules above say what a document must not hold; they are no reason to write less. A very small length means a very short text that holds little more than the values.
- Vary how values are introduced. Real texts often give a name or a number with no label in front of it, when the value needs no cue.
- No remarks about the task, no title that describes the task. No template mark and no mask in place of a value ({{{{name}}}}, [NAME], <EMAIL>, XXXX, ***, [MASKED]), unless FEATURES OF THIS DOCUMENT asks for one: a field without a value stays empty.
- If PERSONS is empty, the document names no person at all.
- Before you answer, read your document once more against rule 7 and remove every value of those kinds that is not a text of the sheet."""

REVIEWER_SYSTEM = f"""You check training documents for a tool that detects personal data. You get the strings of a text that already have a label (LABELLED and PUBLIC URLS), strings of the text that have no label on purpose (NO LABEL ON PURPOSE and ORDINARY WORDS), and the text (TEXT). Find the values of the kinds below that stand in the text and are NOT covered by the labelled strings.

Kinds to report, each with its class name:
{chr(10).join(f"- {name}: {words}" for name, words in CLOSED_IN_WORDS.items())}

A PERSON_NAME is a name that refers to a human being or a character in this text. These are no PERSON_NAME; never report them:
- a word that is no name: a word of a dialect or of slang, a typing error, a short form of an ordinary word (jariv for "j'arrive"), and a word that stands for a person without a name (Anon., anónimo, N.N., unknown).
- the name of an animal (the dog Martina, our cat Felix).
- a name that commemorates a person in the name of a school, a hospital, a foundation, a prize, an airport, a stadium, a square, a street, a law, a disease or a product, also when it is a given name with a surname (Ospedale Giuseppe Moscati, lycée Jean-Moulin, Aeropuerto Adolfo Suárez, Via Garibaldi): the whole is the name of an organisation or a place.
- a surname without a title and without a given name in the name of a company, a practice or a shop (Cabinet Martin, Keller Logistik GmbH, Dupont & Associés).
- the display name of a mailbox of a team, a department or an organisation (From: Amministrazione Nuvola Sarda <amministrazione@nuvolasarda.it>; Service client; Support Team): it names no person.
- the name of an AI assistant, a chat bot or a voice assistant (Tu es Léo, l'assistant de conversation; ask Alexa): it names a program.
The name of a person in the name of the practice, the firm or the shop of that person, which a title or a given name with the surname shows (Praxis Dr. Anna Keller, Cabinet Maître Dupont), is a PERSON_NAME: report the name alone.

Never report:
- names of companies, authorities, towns, regions and countries; dates that are not birth dates, clock times, prices, amounts and quantities; job, age, sex, family, health, nationality, religion and other facts about a person, except a code of a clinical coding system (MEDICAL_CODE above). Another pass labels them.
- the strings under NO LABEL ON PURPOSE.
- row or record numbers, names of service or system accounts (root, admin, svc_..., www-data, noreply, the account of a program in a connection string or a settings file such as postgres://app:...@db or DB_USER=shop_app), file names, hashes, UUIDs (except the id of the record or the account of one person whose field or path names the person: user_id=..., /members/..., Patient/...: a CUSTOMER_ID, or a HEALTH_ID for a patient), trace and request ids, checksums, version, model, article and build numbers, flight and train numbers, seat and room numbers, emergency numbers.
- a mark or a mask that stands in place of a whole value ([NAME], <EMAIL>, XXXX, ***, [MASKED]). A partly masked value (0176 *** 3321, j***@example.org) is a PARTIAL_IDENTIFIER: report it.
- a string under LABELLED together with its key, its field name or a cue word (session_id=..., IBAN ..., Tel. ...): a labelled string is complete as it stands.
- free service numbers (0800, 1-800, 900, numéro vert), emergency numbers and short numbers.
- localhost, and a host or domain name alone that ends in .example, .test, .invalid or .localhost: these names are reserved for examples and reach no one. An e-mail address at such a name is still an EMAIL.
- an age (at 91, 67 y/o): it is no date of birth.
- ECLI codes; paragraph, footnote, page and article numbers; numbers of directives, regulations and laws (Regulation (EC) No 883/2004): no value of any kind above, also in a legal text.
- a place word inside the name of a shop, a practice or a company (Apotheke Dorfplatz, Bar Stazione, Pharmacie de la Gare): without a house number it is a part of that name and no STREET_ADDRESS.
- the name that a cluster generates for a pod or a container (billing-0b4995d7cc-963a2); a bare row key or a counter of a table (id, #, No., pos: 1, 2, 3); a pair of coordinates in which no number has three or more decimal places (lat 46.2, lon 6.1).

ORDINARY WORDS: each word of this list is also a given name or a surname. It has no label, because the document uses it as an ordinary word (a flower, a month, a colour, a trade). Report it as PERSON_NAME only where the text uses it as the name of a person (my niece Violeta; signed: Rose), never where it is the ordinary word.

PUBLIC URLS: each string of this list has the label URL, as the web address of a company, a service or a standard. Report it again, with the right class, when it is more than that: the profile, the page or the record of one person (PROFILE_URL: the whole address), or an address that holds a login, a password, a key, a token or an IP address (report that part alone, with its class).

In a structured document (JSON, form, log, header lines, code) check every field and every key. Return every unlabelled piece under "unlabelled", exactly as it is written in the text, as the shortest string that holds the value, with its class name. Also report a labelled name of a person that stands alone or in another spelling or case; code checks if it is labelled. Return an empty list when nothing is missing.

One more check, for "name_in_thing": a labelled name of a person must name a person where it stands. When a string under LABELLED stands inside the name of a company, a practice, a street, a school or a product (the labelled surname Keller in "Kanzlei Keller & Partner"), its label is wrong there: return the whole name of that thing, exactly as written. The name of a thing that holds no labelled string does not belong there, and the name of a device or a network that holds the name of its owner (iPhone-de-Marie, Famille-Martin) does not either. Return an empty list when there is none."""

REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "unlabelled": {"type": "array", "items": {
            "type": "object", "properties": {"text": {"type": "string"}, "class": {"type": "string", "enum": list(CLOSED_CLASSES)}},
            "required": ["text", "class"], "additionalProperties": False}},
        "name_in_thing": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["unlabelled", "name_in_thing"], "additionalProperties": False,
}

MARK = re.compile(placeholder(r"(\w+)"))
LETTER = re.compile(r"[^\W\d_]")
NO_MATCH = r"(?!)"  # a regular expression that matches nowhere
# The carrier of an inserted value that a writer wrote before the mark (carrier_place): a word of the carrier, and what may
# stand between that word and the mark (quotes, a separator, an opening bracket).
CARRIER_WORD = re.compile(r"[\w.-]{2,}")
BEFORE_MARK = r"[\"'\s:=<(]*$"
# What stands between a street and its town: a comma or one line break (never an empty line).
AFTER_STREET = re.compile(r"[ \t]*,?[ \t]*(?:\r?\n)?[ \t]*")
# A postal code at the start of what follows a street: the code, then a town or the end of the line.
POSTAL_CODE_SHAPE = re.compile(r"(?:\d{5}(?:-\d{3,4})?|\d{4}(?:-\d{3})?|[A-Z]{1,2}\d[A-Z\d]? ?\d[A-Z]{2}|[A-Z]\d[A-Z] ?\d[A-Z]\d)(?=[ \t]+[^\W\d_]|[ \t]*\r?$)", re.MULTILINE)
GLUED_MIN_LENGTH = 8  # a shorter value inside a longer word is a chance match ("Roy" in "Royal")
VARIANT_MIN_LENGTH = 3  # as in write.unlabelled_variant
NAME_WORD_MIN_LENGTH = 4  # a shorter word of a name is a particle (de, van, del)
NEVER_LABELLED = frozenset(taxonomy.NEVER_LABELLED_CONSTANTS + taxonomy.NEVER_LABELLED_ADDRESSES)
PORT_OR_PREFIX = re.compile(r"(?:/\d{1,3}|:\d{1,5})$")  # what a reviewer reports with an address: "0.0.0.0/0", "127.0.0.1:8080"
# A host name that names no real host: localhost, and a name under a top-level domain that RFC 2606 and RFC 6761 reserve for
# examples and tests. A reviewer report of such a name alone (no scheme, no path, no mailbox) is not confirmed.
RESERVED_HOST = re.compile(r"(?:[a-z0-9-]+\.)*(?:localhost|example|invalid|test)", re.IGNORECASE)
HOST_CLASSES = ("URL", "HOSTNAME")  # the classes of a reviewer report that RESERVED_HOST can answer
AGE_NUMBER = re.compile(r"\d{1,3}")  # a reviewer report of the class DATE_OF_BIRTH that is an age ("at 91 you've earned a rest")
# Boundaries of a value: no letter and no digit before it; no letter, no digit and no combining accent after it.
# A written line break or tab (the two characters "\n" in an iCalendar DESCRIPTION or in a quoted string) is a boundary too: its letter is no
# letter of a word (3 of the 18 "value missing" rejects of pilot 2: "...\nState: North Carolina").
BEFORE, AFTER = r"(?:(?<![^\W_])|(?<=\\[nrt]))", r"(?![^\W_]|[\u0300-\u036f])"
GERMAN = "de"  # the language whose grammar changes a name inside the text (german_forms)
GENITIVE_S = re.compile("s" + AFTER)  # after a German name: "Kaisers Ansprüche" names Kaiser, "Kaiserslautern" does not
ADJECTIVE_ENDINGS = "(?:en|em|er|es|e)"
ADJECTIVE = re.compile(rf"([^\W\d_]{{3,}}?){ADJECTIVE_ENDINGS}")  # a German adjective in a name: stem and ending ("Schweizerisch" + "e")
# The head noun of a German organisation name that may stand in the genitive: a capital, then two or more small letters (no
# acronym, no word with a hyphen or a digit). Nouns that take no genitive ending (Partei, Stadt) match too: no text writes "Parteis".
HEAD_NOUN = re.compile(r"[A-ZÄÖÜ][a-zäöüß]{2,}")
GENITIVE_ENDING = "(?:e?s)?"
FRENCH = "fr"  # the language in which "M." before a surname is the title Monsieur (french_titles)
FRENCH_TITLE = "M. "
FULL_NAME_TYPE = "person_full_name"  # the entity type of two names of one person that became one span (merged_names)
BETWEEN_NAMES = (" ", ", ")  # what stands between two names of one person that are one name: "Peppino Agnelli", "Moreno, Julia"
# A web address that starts with a scheme or "www." (not inside a longer name: "x.example/www.pdf"), up to white space, a quote mark
# or a separator of cells.
URL = re.compile(r"(?<![\w./@-])(?:https?://|www\.)[^\s<>\"'`|;,]+", re.IGNORECASE)
URL_HOST = re.compile(r"(?:https?://)?(?:[^/?#@]*@)?(\[[^\]]*\]|[^/?#:]*)", re.IGNORECASE)
URL_TAIL = ".:!?)]}*_~"  # punctuation of the sentence or of the markup after a URL
VARIABLE = re.compile(r"[${}%]")  # in the host of a URL: a variable of a shell, a template or a format string stands for the host
URL_TYPE = "url_public"  # the entity type of a URL that the writer added
# The Host header of an HTTP request ("Host: shop.example:8443"): the domain name; the port stays outside. A request needs this header, so a
# writer adds it also when the sheet gives no domain.
HOST_HEADER = re.compile(r"^Host:[ \t]*((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})(?::\d{1,5})?[ \t]*\r?$", re.MULTILINE)
HOST_TYPE = "domain_name"  # the entity type of the domain of a Host header that the writer added
# A domain with one of these labels resolves only inside a network (HOSTNAME, not URL): label_urls gives it no label and the reviewers judge it.
INTERNAL_LABELS = frozenset({"local", "localdomain", "internal", "intern", "corp", "lan", "intranet", "intra", "int"})
# Classes whose values name or reach a person: a URL of the writer that holds one is no public address.
PERSONAL_IN_URL = ("PERSON_NAME", "USERNAME", "EMAIL")
# Lead decision D17: every valid IP address has a label, also the address of a network range (10.8.0.0/16: the prefix length stays outside).
# An address-shaped string that is no address of a host: after a product name and a slash it is a version (Chrome/120.0.0.0).
IPV4 = re.compile(r"(?<![\w.])(?<![A-Za-z0-9]/)(?:\d{1,3}\.){3}\d{1,3}(?!\w|\.\d)")
IPV6 = re.compile(r"(?<![\w:.])(?=[0-9A-Fa-f]*:[0-9A-Fa-f:]*:)[0-9A-Fa-f]{0,4}(?::[0-9A-Fa-f]{0,4}){2,7}(?![\w:])")
URL_CLASSES = ("URL", "PROFILE_URL")
URL_HEAD, URL_REST = re.compile(r"(?:://|www\.)$", re.IGNORECASE), re.compile(r"[/?#][\w%~-]")  # right before and right after a span of a web address
# A field label at the end of what stands before the label of a value: "Work history: " before "Employment status: employed". A label
# ends with a colon: "name=value" after "Cookie: " is the syntax of a header line.
LABEL_BEFORE = re.compile(r"(?:^|[\s>*#•|-])[^\W\d_][^:=\n\d_]{1,40}:[ \t]*$")  # no digit, no underscore: "snippet_2: " is a key before a quoted line
OWN_LABEL = re.compile(r"[^\W\d_][^:=\n]*:[ \t]*$")  # the text of a value before its first piece is a field label: "Status: " in "Status: single"
URL_SEPARATORS = "/?&=#:.-_"  # what may stand in a URL between two texts of the sheet
# Layouts in which a field label stands at the start of a line. Not the layouts of turns (a speaker label stands there), not a mail (header
# lines) and not the layouts of a syntax.
DOUBLE_LABEL_LAYOUTS = frozenset({"form", "key_value", "table", "letter", "prose", "ocr_scan", "pdf_text", "short_text", "markup"})
# Lead decision D24: layouts of running text, of speech and of messages. Nobody writes or says a form label there ("Web address: http://..." in
# a dating profile, "Utilizador Revolut: @..." in a chat, "Dominio del sitio web: ..." in a caption: 18 of 100 read documents of pilot 3).
# The writer gets no label to copy on these layouts (value_lines), and a document that holds a sheet value right after its label and a colon
# is rejected (check_form_cues).
SENTENCE_LAYOUTS = frozenset({"prose", "chat", "transcript", "subtitle", "prompt", "short_text"})
BEFORE_VALUE = r"[ \t]*:[ \t]*[\"'«“„‘*_`]*$"  # between a field label and its value: a colon, then quote marks or marks of emphasis
# Layouts whose lines start with the sender or the speaker and a colon, and what may stand before that label (a time stamp, brackets, a
# dash): "Name: Ginevra Bellandi speaking, I call about ..." is a turn of a speaker, not the form field "Name". A line that ends with
# the value is a form field there too ("Fecha del documento: 18/02/2025" as a line of a chat).
SPEAKER_LAYOUTS = frozenset({"chat", "transcript"})
BEFORE_SPEAKER = re.compile(r"(?:\[[^\]\n]*\]|\([^)\n]*\)|[^\w\n]|[\d_])*")
TURN_GOES_ON = re.compile(r"[^\n]*\w")  # after the value: more words in the line
SPEAKER_LABEL = re.compile(r"([^\W\d_][^:\n]{0,40}):(?=[ \t]|$)", re.MULTILINE)  # the sender or the speaker of a line, after what BEFORE_SPEAKER takes
# The head of a document: the first block of lines, when it is short and text follows it (in_head). A line "Date: 06-24-2023" there is the
# date line of a dictated letter or of a transcript, no form label in running text (both rejects of the check in pilot 4).
HEAD_LINES, HEAD_LINE_LENGTH = 8, 100
# A cue of an HL7 v2 message names a place, not words: "PID-3", "PID.3" (field 3 of the PID segment), "PID-3 MR" (with the identifier type MR).
HL7_SYNTAX = "HL7 v2"
HL7_CUE = re.compile(r"([A-Z][A-Z0-9]{2})[-.](\d{1,2})(?: ([A-Z]{1,5}))?")
HL7_REPETITION_REST = re.compile(r"[^|~\r\n]*")  # from the end of a value to the end of its repetition of the field
HL7_SEGMENT_END = re.compile(r"[\r\n]")  # a real message ends its segments with a carriage return; a written one with a line break
# The component of an identifier that holds its type code: the fifth ("5668579^^^HOSP^MR"), or the fourth when the identifier has four
# components ("5668579^^^MR", as pilot 4 wrote it). In "5668579^^^MR^SS" the type is SS and MR is the assigning authority.
HL7_TYPE_COMPONENT, HL7_SHORT_TYPE_COMPONENT = 4, 3
# The line of the form of payment of a PNR glues the code of a card payment, the two letters of the card scheme, the card number and
# the expiry: "FOP CCVI4138074276006808/0929". The sheet gives this whole text as one placed value with two pieces (item 5 of the final
# step; the makers: registry_finance.FOP_CARD_FORMAT), so both pieces have their span in each whole copy. Pilot 5b, with the card number
# alone on the sheet: 6 of 38 such lines had a tail glued behind the number ("/EXP", "/EXP-", "/EXP0829", "/1229"), and an expiry after
# a space passed without a span. The line of the form of payment (FOP_LINE: from FOP between boundaries to the end of its line) ends
# after its last span (check_fop_lines): what follows would be a field that no label covers. "NOFOP ..." is no such line, and a span
# before the word FOP is none of the form of payment ("6 RMK FA-2025-00257 FOP/CC", wide_pilot5-fr-004431: a remark with an invoice number).
# The last span of the line is the last one of the form of payment (FOP_CLASSES: the classes of its two pieces). The expiry
# (FOP_END_CLASS) ends a form of payment: what follows an expiry on the line is checked too, up to the next span of these classes.
PNR_SYNTAX, FOP_CUE = "PNR", "FOP"
FOP_LINE = re.compile(rf"{BEFORE}{FOP_CUE}{AFTER}.*")
FOP_CLASSES = ("PAYMENT_CARD", "CARD_EXPIRY")
FOP_END_CLASS = "CARD_EXPIRY"
# A document number in the place of its name (decision D40 N2; wide_sheets.IN_PLACE_VARIATION): a naming word in this many characters before it
# means that the text does not show the variation (named_in_place).
# A label of ACRONYM_LENGTH characters or less is an acronym (PAN, NIR, DNI) and counts only in its own case: "pan" is bread in Spanish.
NAMING_REACH, ACRONYM_LENGTH = 45, 4
# The name of the document in a field label is the label without its number word: "Passport number" -> "Passport", "N° de carte
# bancaire" -> "carte bancaire", "Reisepass-Nr." and "Reisepassnummer" -> "Reisepass" (document_names). A name of less than
# DOCUMENT_NAME_LENGTH characters is none ("cc" of "cc_number"; an acronym such as DNI is a label of its own).
NUMBER_WORD = re.compile(r"(?i)(?<![^\W\d_])(?:n\.?[ \t]?[°º]|(?:number|num[ée]ro|número|nummer|núm|num|nro|no|nr|n)(?![^\W\d_])\.?)|(?<=[^\W\d_]{3})(?:nummer|nr)(?![^\W\d_])\.?|[#°º]")
NAME_EDGE = r"(?:[\s_.:,;/'’-]|(?i:\b(?:de|du|des|del|della|dello|dell|di|do|da|dos|das|der|of|the|la|le|el|il|d|l)\b))+"
NAME_START, NAME_END = re.compile(rf"^{NAME_EDGE}"), re.compile(r"[\s_.:,;/'’-]+$")
DOCUMENT_NAME_LENGTH = 4
# The kind of a look-alike in meta["no_label"]: its name up to the notes for the writer ("EAN-13 barcode of a product; it stands in B1",
# "number of a form template (not personal data; ...)", "statement number (tag :28C:); it has no label").
KIND_END = re.compile(r" \(|;")
NAME_WORD_KIND = "ordinary word that is also a name"
PLAIN_KIND = "cell of the column {}"  # the kind of a cell of a plain column of a block (Block.plain): "cell of the column Status"
# A look-alike of a block of this many characters or more counts at every place of the text, not only inside the block: a string of
# this length is no chance match (as GLUED_MIN_LENGTH), and a writer repeats it (seen live at gate G3: the Base64 page cursor of a block
# a second time in the lines of the writer, without a place in meta["no_label"]).
LONG_LOOKALIKE = 8
# A header line of a mail or of a forwarded message, in the six languages. Two such lines one after the other are the head of a mail (a pasted
# mail in a prompt, a quoted message in a chat): "Date: 03/04/2026" is no form label there.
MAIL_HEADER = re.compile(r"[ \t>]*(?:From|To|Cc|Bcc|Date|Sent|Subject|Reply-To|De|À|A|Cci|Envoyé|Objet|Para|CCO|Fecha|Enviado|Asunto|Von|An|Datum|Gesendet|Betreff"
                         r"|Da|Ccn|Data|Inviato|Oggetto|Cco|Enviada|Assunto)[ \t]*:", re.IGNORECASE)
# Reviewer reports of a full date as a date of birth, a card expiry or a partly masked value (4 of 43 "unlabelled value" rejects of pilot 2,
# all by Sonnet: "Fecha: 26/07/2025" of a mail header as PARTIAL_IDENTIFIER). A full date is one of these only with its cue near it.
FULL_DATE = re.compile(rf"(?<![\w/.-])(?:{date_shapes.FULL_DAY.pattern}|{date_shapes.WORD_DAY})(?![\w/-])")
DATE_REPORT_CUES = {
    "DATE_OF_BIRTH": re.compile(r"\b(?:born|birth\w*|d\.?o\.?b\b|bday|née?s?\b|naiss\w*|anniversaire|nac\b|nacid[oa]s?|nació|nacimiento|cumpleaños|geboren|geb\b"
                                r"|geburt\w*|nat[oaie]\b|nascita|compleanno|nasc\w*|aniversário)", re.IGNORECASE),
    "CARD_EXPIRY": re.compile(r"\b(?:exp\w*|valid\w*|válid\w*|venc\w*|caduc\w*|scad\w*|gültig\w*|ablauf\w*|thru)", re.IGNORECASE),
    "PARTIAL_IDENTIFIER": re.compile(NO_MATCH),  # a full date is never a partly masked value
}
# Lead decision D25: one pattern for every full date in digits of a document. The sheet names it (WideSheet.date_style, a name of
# makers.DATE_STYLES), the writer is told (date_note) and a document whose date spans in digits show two patterns is rejected
# (check_date_patterns): in pilot 3 the writer added dates in a pattern of its own to 8.3% of the documents with two such dates
# ("Data: 12/11/2022" beside "Data di nascita: 19.02.63"). The ISO pattern is the shape of a machine syntax and counts for no mix.
NUMERIC_DAY = re.compile(r"(\d{1,2})([./-])(\d{1,2})\2(?:\d{4}|\d{2})")  # a day, a month and a year in digits, the year last
DAY_MONTH_STYLES = tuple(style for style in makers.DATE_STYLES if style != ISO_DATE_STYLE)
SEPARATOR_WORDS = {"/": "a slash", ".": "a dot", "-": "a hyphen"}
DATE_SPAN_CLASSES = ("DATE", "DATE_OF_BIRTH")
# Lead decision D26: a log shows the hosts and the logins of the sheet and has no field that is empty on every line; a configuration file
# with a secret in clear holds no variable in place of another value. Pilot 3: 13 of 15 logs held host=localhost, 127.0.0.1 or user=-
# (9 of them on a fifth of their lines or more), and 23 of 29 configuration files a ${VAR} beside a secret in clear.
FILLER_FIELD = re.compile(r"(?<![\w.-])[\w.-]+=(?:localhost|127\.0\.0\.1|-)(?=[\s,;\])\"']|$)", re.MULTILINE)  # host=localhost, ip=127.0.0.1, user=-
FILLER_LINES, FILLER_SHARE = 3, 0.2  # a log with a filler field on this many lines and on this share of its lines is rejected
FILE_VARIABLE = re.compile(r"\$\{[A-Za-z_][\w.:-]*\}")  # ${DB_HOST}, ${VPN_SUBNET:-none}
SECRET_CLASSES = ("PASSWORD", "PIN_OR_CODE", "API_KEY_TOKEN", "PRIVATE_KEY")
# The token limit of the write call: it holds the thinking of the model and the answer. Pilot 5: 6 writer answers were cut at the limit of
# then (max(8000, 10 x words)), all by Haiku, 4 of them on its 13 case-law sheets; a finished Haiku answer used up to 10,097 tokens. Above
# WRITE_TOKENS_MOST the SDK refuses a call without streaming (it expects 3,600 s x tokens / 128,000, and allows 600 s).
WRITE_TOKENS_LEAST, WRITE_TOKENS_PER_WORD, WRITE_TOKENS_MOST = 16000, 16, 21333
# The token limit of a reviewer call (item 3 of the final step). Pilot 5b: 1 of 2,433 reviewer answers was cut at the limit of then
# (3,000) and cost a reject; 2 answers used more than 2,000 tokens.
REVIEW_TOKENS = 6000
TYPO_VARIATION = "typos_near_value"  # the writer makes typing errors in the words around the values: a reviewer must know (reviewer_prompt)
# What may stand next to a word of running text; a dot or a colon only at the end of a sentence ("rose." but not "rose.baker").
WORD_BEFORE, WORD_AFTER = re.compile(r"(?:^|[\s'’(«“\"])$"), re.compile(r"(?:$|[\s,;!?)»”\"'’]|[.:](?:\s|$))")


def is_copy_only(value: SheetValue, piece: Piece) -> bool:
    """True for a piece that has its label only inside a whole copy of the text of its value, beside a piece that code also finds at
    other places: the title in the heading name of a case-law text ("ADVOCATE GENERAL" in "ADVOCATE GENERAL BELL": item 6 of the final
    step, which replaces decision D40 J5 for headings). For the rules of the surname such a title is a part of the carrier, as it was
    before it had a label. The title in another form ("Advocate General Bell") has no span from the sheet: the annotator pass reads it."""
    return value.entity_type == wide_sheets.HEADING_TYPE and piece.entity_type == wide_sheets.HEADING_TITLE_TYPE


def matched_pieces(value: SheetValue) -> list[Piece]:
    """The pieces of a value without the labelled part of its carrier (is_copy_only)."""
    return [piece for piece in value.pieces if not is_copy_only(value, piece)]


def is_placed(value: SheetValue) -> bool:
    """True if code labels the value only inside a copy of its whole text (taxonomy: placed_occurrence, and every short value)."""
    pieces = matched_pieces(value)
    return value.match == "placed_occurrence" or pieces[-1].end - pieces[0].start < taxonomy.MIN_FREE_MATCH_LENGTH


def has_carrier(value: SheetValue) -> bool:
    """True if the text of the value holds more than the part that code matches (matched_pieces)."""
    pieces = matched_pieces(value)
    return pieces[0].start > 0 or pieces[-1].end < len(value.text)


def under_its_tag(sheet: WideSheet, value: SheetValue) -> bool:
    """True for a placed value that a file of a fixed syntax holds alone under its tag (lead decision B16 of gate G2): a value of a
    placed type without a carrier and with a cue (the tag) on a sheet of SYNTAX_FILES ("12 RUE DES LILAS, BAT C" under ":50K:" of an
    MT103). The line of the tag is its carrier, so each copy of its whole text has the label. A short value is none: a bare "F" is no
    value at every place."""
    return (sheet.document_type in SYNTAX_FILES and bool(value.cue) and value.match == "placed_occurrence" and not has_carrier(value)
            and len(value.text) >= taxonomy.MIN_FREE_MATCH_LENGTH)


def is_written(value: SheetValue) -> bool:
    """True if the writer copies the text of the value: code does not put it into the document."""
    return not value.insert and value.block is None


def is_name_word(value: SheetValue) -> bool:
    """True for a look-alike that is an ordinary word spelled like a name of a person (rose, Olive): it has no label as long as
    the text uses it as the ordinary word."""
    return not value.pieces and taxonomy.ENTITY[value.entity_type].label_class == "PERSON_NAME"


# Given names and surnames of the name pools that are also a common word of the language, without case and accents. The pool "word_name"
# lacks them, so the word in lower case in running text counted as the name without its label: both "unlabelled variant" rejects of pilot 3
# were false ("módulo 1: marco teórico" beside Marco, "iscritti nella sezione" beside Nella; "sarà" reads as Sara without its accent).
# Found by results/logs/wide_fix4/writer/name_words.py: a hand-made list of common words of each language (this machine holds no word
# list) that are a name of one word in a pool of a country of the language. A name with a capital letter still needs its label, and a
# reviewer still reports the word where the text uses it as a name.
NAME_WORDS = {
    "en": "banjo banks bell brown burns butler butt dev fudge garnet gill gray green hall heath homer ivory misty nick park patty pike power price randy "
          "robin savage sue tan walker wall ward white yaw young",
    "fr": "barbier bise claire clement constant conte gay jade jean lise marc marechal max mercier normand olivier page parfait pascal pire placide racine "
          "rime urbain",
    "es": "angeles arias asuncion baron becerra blanca candida clara clemente copa cortes costa cuadrado cuervo cuevas cure delfin diez domingo dulce duque "
          "franco fuentes gallego hoyos iglesias jesus lengua llano llanos lozano marco marino mira mora morales naranjo natividad nieto paloma parra "
          "pascual pena plata prieto pura reyes rocio rojas romano roque rosario salvador santos segundo selva serrano sierra sobrino soler tapia torres "
          "vera villa",
    "de": "ernst gut kraus kurz lange urban",
    "it": "ali amato barbieri benedetti conte conti domenica fabbri farina ferri fontana fortunato franco gaia galli gatti gemma gentile grassi greco lei "
          "lino lombardi lombardo marco marini monti nella norma pasquale pellegrini pellegrino remo ricci romano russo sala sara testa vacca villa vitale "
          "vittoria",
    "pt": "amaro arruda benedita bezerra branca ceu conceicao dores faria franco frota guerreiro jesus leme marques matos morais nascimento neves piedade "
          "pires pontes quaresma rego reis rosario salvador tomas trindade valente vasco vitoria",
}
if set(NAME_WORDS) != set(LANGUAGES):
    raise ValueError("NAME_WORDS must list the six languages")


@functools.cache
def ordinary_words(lang: str) -> frozenset[str]:
    """The ordinary words of a language that are spelled like a name (the pool "word_name" of its countries, the months and the common words
    of NAME_WORDS), without case and accents. The sheet builder draws its names from the same pools."""
    pools = load_pools()
    words = [word for country in taxonomy.LANGUAGE_COUNTRIES[lang] for word in pools[country]["word_name"]]
    return frozenset(fold(word)[0] for word in [*words, *MONTHS[lang], *NAME_WORDS[lang].split()])


def reads_in(date: str, style: str) -> bool:
    """True if a full date in digits (NUMERIC_DAY) is written in a date style of DAY_MONTH_STYLES: the separator, the order of day and month
    as far as the numbers show it (a number above 12 is a day), and the width of day and month ("DD": two digits; "D": no leading zero).
    The year may have four digits or two."""
    found = NUMERIC_DAY.fullmatch(date)
    separator = next(char for char in style if not char.isalpha())
    if not found or found[2] != separator:
        return False
    for digits, part in zip((found[1], found[3]), style.split(separator)):
        if not 1 <= int(digits) <= (31 if part[0] == "D" else 12) or (len(digits) != 2 if len(part) == 2 else digits[0] == "0"):
            return False
    return True


def numeric_dates(sheet: WideSheet) -> list[str]:
    """The full dates in digits with the year last that the values and the blocks of a sheet hold as a date or a date of birth."""
    return [holder.text[piece.start:piece.end] for holder in [*sheet.values, *sheet.blocks] for piece in holder.pieces
            if piece.label_class in DATE_SPAN_CLASSES and NUMERIC_DAY.fullmatch(holder.text[piece.start:piece.end])]


def check_sheet(sheet: WideSheet) -> None:
    """Raise ValueError for a sheet that the sheet builder must not give (an error of the code, not of the writer)."""
    def fail(problem: str) -> None:
        raise ValueError(f"sheet {sheet.id}: {problem}")

    if sheet.date_style and sheet.date_style not in makers.DATE_STYLES:
        fail(f"{sheet.date_style!r} is not a date style of makers.DATE_STYLES")
    if not sheet.date_style and numeric_dates(sheet):
        fail("no date_style on a sheet with a date in digits: build the sheets again with the sheet builder of round 4 (lead decision D25)")

    if sheet.writer not in ALLOWED_MODELS:
        fail(f"the writer {sheet.writer} is not allowed")
    if sheet.lang not in LANGUAGES or sheet.document_type not in taxonomy.DOCUMENT:
        fail("unknown language or document type")
    if sheet.key_language not in ("", ENGLISH, sheet.lang):
        fail(f"the key_language {sheet.key_language!r} is neither English nor the language of the sheet")
    if not sheet.key_language and taxonomy.DOCUMENT[sheet.document_type].layout in KEY_LAYOUTS:
        fail("no key_language on a sheet of a layout with keys: build the sheets again with the sheet builder of round 5 (lead decision D18)")
    for stage, ids in (("writer", sheet.writer_variations), ("post", sheet.post_variations), ("sheet", sheet.sheet_variations)):
        if any(variation not in taxonomy.VARIATION or taxonomy.VARIATION[variation].stage != stage for variation in ids):
            fail(f"a variation in {ids} is not a variation of stage {stage}")
    keys = [value.key for value in sheet.values] + [block.key for block in sheet.blocks]
    if len(set(keys)) != len(keys):
        fail("a key stands twice")
    blocks = {block.key for block in sheet.blocks}
    for holder in [*sheet.values, *sheet.blocks]:
        end = 0
        for piece in holder.pieces:
            if not end <= piece.start < piece.end <= len(holder.text) or "\n" in holder.text[piece.start:piece.end] or piece.label_class not in taxonomy.CLASS:
                fail(f"{holder.key}: a piece is out of order, outside the text, over a line break or of an unknown class")
            end = piece.end
    for value in sheet.values:
        if not value.text or any(not form for form in value.forms) or value.forms and not value.pieces or value.entity_type not in taxonomy.ENTITY:
            fail(f"{value.key}: an empty text, an empty form, forms without a piece, or an unknown entity type")
        if value.block is not None and value.block not in blocks or value.person is not None and not 0 <= value.person < len(sheet.persons):
            fail(f"{value.key}: unknown block or person")
        if value.pieces and is_written(value) and is_placed(value) and not has_carrier(value) and not under_its_tag(sheet, value):
            fail(f"{value.key}: a placed value needs a carrier, a block or insert")
        if is_name_word(value) and value.required:
            fail(f"{value.key}: an ordinary word that is also a name must be a value that the writer may leave out")
    for block in sheet.blocks:
        problem = file_problem(with_prefixes_bound(block.text) if block.layout == "xml" else block.text, block.layout, block.text) if block.layout in FILE_LAYOUTS else ""
        if problem:
            fail(f"{block.key}: the block is no valid {block.layout}: {problem}")


def person_names(sheet: WideSheet, index: int) -> list[str]:
    """The texts with which the writer may name a person in its own words: each name of the person that the sheet matches at every
    occurrence, and its allowed forms. A name inside a carrier, a login or a device name is no such text."""
    names = [text for value in sheet.values for text in (value.text, *value.forms)
             if value.person == index and value.pieces and not value.insert and not has_carrier(value) and not is_placed(value)
             and all(piece.label_class == "PERSON_NAME" for piece in value.pieces)]
    return list(dict.fromkeys(names))


def described_person(sheet: WideSheet, index: int) -> str:
    person = sheet.persons[index]
    birth, today = datetime.date.fromisoformat(person.birth), datetime.date.fromisoformat(sheet.date)
    age = today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))
    if age < 1:
        who = "baby girl" if person.sex == "F" else "baby boy"
    elif age < 18:
        who = f"{'girl' if person.sex == 'F' else 'boy'} of {age}"
    else:
        who = f"{'woman' if person.sex == 'F' else 'man'} of {age}"
    names = person_names(sheet, index)
    naming = (f"Named only as: {'; '.join(names)}." if names else
              "No name to write: in running text the role, in the words of the language of the document; a field for the name of this person stays empty.")
    return f"- P{index + 1}: {person.role} (a {who}). {naming}"


def quoted(text: str) -> str:
    """A text of the sheet as the writer sees it: on its line, or between <<< and >>> when it has several lines."""
    if "\n" not in text:
        return f"  text: {text}"
    return f"  text ({text.count(chr(10)) + 1} lines, keep the line breaks; the lines between <<< and >>>):\n<<<\n{text}\n>>>"


def content_note(text: str) -> str:
    lines = text.count("\n") + 1
    return f"{len(text)} characters on one line" if lines == 1 else f"{lines} lines"


def around_note(value: SheetValue) -> str:
    """For an inserted value with a carrier: what the program writes around the value, with "…" for each labelled piece ('"private_key": "…"').
    Without it the writer writes the key or the quotes a second time around the mark."""
    if not has_carrier(value):
        return ""
    shown, end = [], 0
    for piece in value.pieces:
        shown += [value.text[end:piece.start], "…"]
        end = piece.end
    return f"; the program writes all of {''.join(shown) + value.text[end:]} where … is the value: write the mark alone, with nothing of this around it"


def is_in_place(sheet: WideSheet, value: SheetValue) -> bool:
    """True for a document number that stands in the place of its name (decision D40 N2): on a sheet with the variation
    wide_sheets.IN_PLACE_VARIATION, a written number of its classes that the sheet gives bare and without a cue. The sheet builder leaves
    the cue on a number that only its cue tells apart (wide_sheets.KEEPS_ITS_CUE: a free-shape number of another country, the driving
    licence of Spain and of Colombia): such a number is none."""
    return (wide_sheets.IN_PLACE_VARIATION in sheet.writer_variations and is_written(value) and not value.cue and len(value.pieces) == 1
            and not has_carrier(value) and value.pieces[0].label_class in wide_sheets.IN_PLACE_CLASSES)


def in_place_values(sheet: WideSheet) -> list[SheetValue]:
    return [value for value in sheet.values if is_in_place(sheet, value)]


def value_lines(sheet: WideSheet, value: SheetValue) -> str:
    """The lines of one labelled value in the writer prompt."""
    owner = f" (person P{value.person + 1})" if value.person is not None else ""
    head = f"- {value.name}{owner}."  # without the key: a key that the writer never sees cannot stand in the document
    required_cue = taxonomy.ENTITY[value.entity_type].evidence == "cue"
    in_sentences = taxonomy.DOCUMENT[sheet.document_type].layout in SENTENCE_LAYOUTS  # lead decision D24: no field label to copy
    if value.cue and value.block is None and required_cue and in_sentences:
        # dry run of round 4: "Pelo Número do pedido PO-437138 eu já separo a caixa", "meu Usuário Revolut é ..." in the turns of a chat
        head += (f' Its cue word "{value.cue}" stands in the same sentence or the same turn, as ordinary words of that sentence, without the capital '
                 f'letter of a field label (a name, an abbreviation and a German noun keep theirs): never as a label with a colon ("{value.cue}: ...").')
    elif value.cue and value.block is None and required_cue:
        head += f' Cue "{value.cue}": it must stand in the same line, field or sentence.'
    elif value.cue and value.block is None and not in_sentences:
        head += f' Usual label: "{value.cue}".'
    elif is_in_place(sheet, value):
        head += (" Write it where the sentence would name this document of the person, without the word that names it (\"send a copy of your ...\", "
                 "\"I entered ... and it was declined\"): no naming word and no label in the words before it.")
    if value.insert:
        return f"{head}\n  mark: {placeholder(value.key)} (a program puts the value there: {content_note(value.text)}{around_note(value)})"
    if value.block is not None:
        if is_placed(value):
            return f"{head} Stands inside {placeholder(value.block)}; write it nowhere else."
        return f"{head} Stands inside {placeholder(value.block)}; if the text names it again, then exactly as given.\n{quoted(value.text)}"
    if not value.required:
        head += " You may leave it out."
    if is_placed(value) and not under_its_tag(sheet, value):
        bare = "; ".join(f'"{value.text[piece.start:piece.end]}"' for piece in matched_pieces(value))
        head += f" A phrase: copy it whole, and write {bare} nowhere else."
    if value.forms:
        head += f" Other allowed forms: {'; '.join(value.forms)}."
    return f"{head}\n{quoted(value.text)}"


def item_lines(value: SheetValue) -> str:
    """The lines of one look-alike in the writer prompt. An ordinary word that is also a name gets the same words on every sheet."""
    if is_name_word(value):
        return ("- an ordinary word of the language that is also a name of persons. Use it only when a sentence that the document has anyway holds this "
                "word in its ordinary meaning, never as the name of a person, an animal or a thing. Add no sentence and no detail for it: else leave it "
                f"out.\n{quoted(value.text)}")
    return f"- {value.name}.{'' if value.required else ' You may leave it out.'}\n{quoted(value.text)}"


def csv_rows(text: str, delimiter: str) -> list[list[str]]:
    """The rows of CSV text, without the empty lines. csv.Error for a quote mark that the format does not allow."""
    return [row for row in csv.reader(io.StringIO(text), delimiter=delimiter, strict=True) if row]


def csv_delimiter(text: str) -> str:
    """The delimiter of CSV text: the one of DELIMITERS that cuts the first row into the most fields; of two such delimiters, the one
    that gives every row the same number of fields ("Nom, prénom;Âge" over rows with ";")."""
    def fit(delimiter: str) -> tuple[int, bool]:
        try:
            rows = csv_rows(text, delimiter)
        except csv.Error:
            return 0, False
        return len(rows[0]) if rows else 0, len({len(row) for row in rows}) == 1

    return max(DELIMITERS, key=fit)


def is_json_lines(text: str) -> bool:
    """True for the JSON Lines of a valid JSON block: the text is no single JSON value (check_sheet: then each line is an object)."""
    try:
        json.loads(text)
    except json.JSONDecodeError:
        return True
    return False


def xml_prefixes(text: str) -> list[str]:
    """The namespace prefixes of the element names of an XML text, in the order of their first use ("cac", "cbc" in a UBL invoice)."""
    return list(dict.fromkeys(XML_PREFIX.findall(text)))


def with_prefixes_bound(text: str) -> str:
    """An XML block inside an element that declares the namespace prefixes of the block: the block of a file of a fixed syntax
    (<cbc:ID> in a UBL invoice) is a part of a file whose root element declares them, and does not parse alone."""
    prefixes = xml_prefixes(text)
    return f"<file {' '.join(f'xmlns:{prefix}="urn:{prefix}"' for prefix in prefixes)}>{text}</file>" if prefixes else text


def file_problem(text: str, layout: str, table: str) -> str:
    """Why a text is no valid data file of this layout; "" when it is one.

    json: one JSON value, or JSON Lines (two or more lines, each one a JSON object). xml: well-formed, with one root element.
    csv: every row has the same number of fields with the delimiter of `table` (the block of the sheet, or the text itself);
    empty lines and comment lines that start with "#" are no rows.
    """
    if layout == "json":
        try:
            json.loads(text)
        except json.JSONDecodeError as whole:
            lines = [line for line in text.split("\n") if line.strip()]
            try:
                objects = [json.loads(line) for line in lines]
            except json.JSONDecodeError:
                return f"{whole.msg} at line {whole.lineno}"
            if len(lines) < 2 or not all(isinstance(found, dict) for found in objects):
                return f"{whole.msg} at line {whole.lineno}"
    elif layout == "xml":
        try:
            ET.fromstring(text)
        except ET.ParseError as problem:
            return str(problem)
    elif layout == "csv":
        rows = "\n".join(line for line in text.split("\n") if not line.startswith("#"))
        try:
            counts = Counter(len(row) for row in csv_rows(rows, csv_delimiter(table)))
        except csv.Error as problem:
            return str(problem)
        if len(counts) != 1:
            return f"rows of {' and '.join(map(str, sorted(counts)))} columns"
    else:
        raise ValueError(f"the layout {layout} is no data file")
    return ""


def block_form(block: Block) -> str:
    """What a block is and where its mark stands, for the writer. A block of a data file (FILE_LAYOUTS) must leave the file valid:
    a JSON value stands after a key, JSON Lines make the whole file JSON Lines, an XML element stands inside the root element,
    and CSV rows are the only rows of the file."""
    size, mark = content_note(block.text), placeholder(block.key)
    if block.layout == "json" and is_json_lines(block.text):
        return (f"JSON Lines ({size}, one JSON object on each line). The whole file is JSON Lines: write the mark alone on its line; every line that you "
                "write is one JSON object on one line, with no array or object around the lines and no comma after a line.")
    if block.layout == "json":
        kind = "object with the fields of one record" if isinstance(json.loads(block.text), dict) else "array of records"
        # No example key: a writer copied the key of the example ("records", "data") into the file, and a block under a key that says nothing
        # was a tell of pilot 2 ('"enregistrement": {"enregistrement": {...}}').
        return (f"one JSON {kind} ({size}). Write the mark where a JSON value stands: after a key of yours and its colon, not between quotes, with a "
                "comma after it only when another key follows. Your key says what the block is in this file (the person by role, the order, the "
                "device, the list of entries): never a word such as record, data, item or result.")
    if block.layout == "xml":
        return (f"XML elements without an element around them ({size}): the fields of one record, or the records of a list. Write the mark alone on its "
                "line inside the element of yours that holds them (the element of the person, of the order, of the list), with the indent of a child of "
                "that element. Your element has a name that says what it is: never a word such as record, data, item or entry.")
    if wide_render.is_head(block.layout, block.text):
        return (f"the head of the document ({size}): the data of the person or the record that the document is about, one 'Field name: value' per line. Write "
                "the mark alone on its line, where these data stand in such a document. The table of the document is yours: below the head, write the "
                "rows that this kind of document lists (its results, positions, entries or charges), with a header row and three or more rows in the "
                "plain columns of such a table (a date, a code, a quantity, an amount, a status). No row and no column of yours repeats a field of the "
                "head, and no cell holds a value of the kinds of rule 7.")
    if block.layout == "csv":
        rows = csv_rows(block.text, csv_delimiter(block.text))
        records = f"a header row and {len(rows) - 1} records" if header_lines(block) else f"{len(rows)} records without a header row"
        return (f"the rows of the file ({records}, {len(rows[0])} columns; the delimiter is {DELIMITERS[csv_delimiter(block.text)]}). The block is the whole "
                "file: write the mark alone on its line and nothing else. No comment line, no count of the rows, no title, no letter and no message "
                "to a reader.")
    return f"a part in the layout '{block.layout}' ({size}). Write the mark alone on its line."


def header_lines(block: Block) -> list[str]:
    """The lines at the head of a table, of CSV rows or of fixed-width records that hold no value: the header row and the rule lines around it.
    None for the one record of a table layout, which code writes as field lines (wide_render.is_head)."""
    if block.layout not in HEADER_BLOCKS or wide_render.is_head(block.layout, block.text):
        return []
    if not block.pieces:  # rows without a labelled value: the first row is the header
        return block.text.split("\n")[:1] if "\n" in block.text else []
    return block.text[:block.text.rfind("\n", 0, block.pieces[0].start) + 1].split("\n")[:-1]


def block_sample(block: Block) -> str:
    """The first line of a block that holds a value, with "…" in place of each value and cut after SAMPLE_LENGTH characters: it shows the
    writer the syntax of the block (the separator, the quotes, the way of writing keys) without a value to copy."""
    first_value = min(piece.start for piece in block.pieces)
    start, end = block.text.rfind("\n", 0, first_value) + 1, block.text.find("\n", first_value)
    end = len(block.text) if end < 0 else end
    shown, at = [], start
    for piece in block.pieces:
        if start <= piece.start < end:
            shown += [block.text[at:piece.start], "…"]
            at = piece.end
    line = "".join(shown) + block.text[at:end]
    return line.strip() if len(line) <= SAMPLE_LENGTH else line[:SAMPLE_LENGTH].strip() + " ..."


def key_case(block: Block) -> tuple[str, str] | None:
    """The case of the keys of a block and the first key that shows it: ("camelCase", "fullName"). None for a block without keys, with
    keys in words or with keys of one word."""
    if block.layout not in KEYED_BLOCKS:
        return None
    for key in BLOCK_KEY.findall(block.text):
        for name, shape in KEY_CASES:
            if shape.fullmatch(key):
                return name, key
    return None


def block_line(block: Block) -> str:
    """The line of one block in the writer prompt. A block with a header row: the row, which the writer must not write again. Every
    other block with a value: one line of it without its values, as the model of the lines that the writer writes around it, and
    the case of its keys. The writer sees the block as it stands in the file (unwrapped)."""
    block = unwrapped(block)
    header = next((line.strip() for line in header_lines(block) if LETTER.search(line)), "")
    first = block.text.split("\n", 1)[0]
    fields = block.layout in FIELD_BLOCKS or wide_render.is_head(block.layout, block.text)  # field lines: the writer writes more such lines around them
    if header:
        shows = f' The program writes its header row too: "{header}". Do not write this row or its columns again.'
    elif block.layout in HEADER_BLOCKS and not fields:
        shows = ""
    else:
        shows = f' It starts with the line "{first}".' if first != block.text and all(piece.start >= len(first) for piece in block.pieces) else ""
        case = key_case(block)
        shows += f" Its keys are written in {case[0]} ({case[1]}): write every key and every element name of yours in {case[0]} too." if case else ""
        shows += " Every field line of yours is written the same way: the same sign between the name and the value, the same capitals." if fields else ""
        shows += f" Its lines are written like this one, where … is a value: {block_sample(block)}" if block.pieces else ""
        prefixes = xml_prefixes(block.text) if block.layout == "xml" else []
        if prefixes:
            shows += (f" Its element names have the namespace prefixes {', '.join(prefixes)}: the root element of your file declares each of them "
                      f"(xmlns:{prefixes[0]}=\"...\"), as a real file of this format does.")
    return f"- {placeholder(block.key)}: {block_form(block)} A program puts it there.{shows}"


def moved(block: Block, text: str, places: Sequence[int]) -> Block:
    """The block with another text: places[index] says where the character `index` of the old text stands in the new one. The pieces
    and the plain cells (Block.plain) move with their characters: each one from its first to its last character."""
    return Block(block.key, block.layout, text,
                 [Piece(places[piece.start], places[piece.end - 1] + 1, piece.label_class, piece.entity_type) for piece in block.pieces],
                 [PlainCell(places[cell.start], places[cell.end - 1] + 1, cell.column) for cell in block.plain])


def relined(text: str, lead: Callable[[str, str], str]) -> tuple[str, list[int]]:
    """The text with the white space at the start of each line replaced by lead(that white space, the rest of the line), and where each
    character of the text stands in the result (a character of the replaced white space: at the start of its line)."""
    lines: list[str] = []
    places: list[int] = []
    size = 0
    for line in text.split("\n"):
        rest = line.lstrip(" \t")
        space = line[:len(line) - len(rest)]
        new = lead(space, rest)
        places += [size] * len(space) + [size + len(new) + index for index in range(len(rest) + 1)]
        lines.append(new + rest)
        size += len(new) + len(rest) + 1
    return "\n".join(lines), places


def unwrapped(block: Block) -> Block:
    """An XML block without its outer element and one level less indented: the fields of one record, or the records of a list.

    wide_render gives an XML block as one element, so that the block parses alone. In the file the element that the writer wrote around
    the mark holds the content: a second element with a neutral name inside it ('<ficha>', '<voce>', '<record>') was a tell of pilot 2.
    An outer element with attributes or with a labelled piece or a plain cell in its tags carries content and stays, and so does an
    element that holds text and no child element. Every other block stays as it is.
    """
    found = OUTER_ELEMENT.fullmatch(block.text) if block.layout == "xml" else None
    if (not found or not CHILD_ELEMENT.match(found.group(2))
            or any(place.start < found.start(2) or place.end > found.end(2) for place in [*block.pieces, *block.plain])):
        return block
    inner = found.group(2)
    unit = inner[:len(inner) - len(inner.lstrip(" \t"))]
    text, places = relined(inner, lambda space, rest: space[len(unit):] if unit and space.startswith(unit) else space)
    return moved(block, text, [0] * found.start(2) + places)  # the characters before the content are gone: no piece and no cell stands there


def indent_unit(lines: Iterable[str]) -> str:
    """The white space of one level of indentation: the shortest white space at the start of a line. "" when no line is indented."""
    spaces = [line[:len(line) - len(line.lstrip(" \t"))] for line in lines if line.strip()]
    return min((space for space in spaces if space), key=len, default="")


def spread_json(text: str, unit: str) -> tuple[str, list[int]]:
    """JSON text of one line, written over several lines with `unit` as the indentation of one level, and where each character of the
    text stands in the result. The strings and the numbers stay as they are; a colon gets one space after it."""
    out: list[str] = []
    places: list[int] = []
    size = depth = 0
    in_string = escaped = False

    def put(piece: str) -> None:
        nonlocal size
        out.append(piece)
        size += len(piece)

    for index, char in enumerate(text):
        closes_empty = char in "}]" and text[:index].rstrip()[-1:] in "{["
        if not in_string and char in "}]" and not closes_empty:
            depth -= 1
            put("\n" + unit * depth)
        places.append(size)
        if in_string:
            put(char)
            in_string, escaped = escaped or char != '"', char == "\\" and not escaped
        elif not char.isspace():
            put(char)
            in_string = char == '"'
            if char in "{[" and text[index + 1:].lstrip()[:1] not in "}]":
                depth += 1
                put("\n" + unit * depth)
            elif char == ",":
                put("\n" + unit * depth)
            elif char == ":":
                put(" ")
    return "".join(out), places + [size]


def spread_xml(text: str, unit: str) -> tuple[str, list[int]]:
    """XML text of one line, written with one element per line and `unit` as the indentation of one level, and where each character of
    the text stands in the result. An element with text and no child element stays on one line."""
    tokens = [(match.start(), match.group()) for match in XML_TOKEN.finditer(text)]
    out: list[str] = []
    places = [0] * (len(text) + 1)
    size = depth = 0
    inline = False  # inside an element that stays on one line
    for number, (start, token) in enumerate(tokens):
        closing, opening = token.startswith("</"), OPENING_TAG.fullmatch(token) is not None
        depth -= closing and not inline
        lead = "" if inline or not out else "\n" + unit * depth
        for offset in range(len(token)):
            places[start + offset] = size + len(lead) + offset
        out.append(lead + token)
        size += len(lead) + len(token)
        after = tokens[number + 1][1] if number + 1 < len(tokens) else ""
        if opening:
            inline = after.startswith("</") or not after.startswith("<") or after.startswith("<![CDATA[")
            depth += not inline
        elif closing:
            inline = False
    places[len(text)] = size
    return "".join(out), places


def spread(block: Block, unit: str) -> Block:
    """A JSON or XML block of one line as a block of several lines (spread_json, spread_xml), with its pieces and its plain cells at
    their new places."""
    return moved(block, *(spread_json if block.layout == "json" else spread_xml)(block.text, unit))


def on_one_line(block: Block) -> Block:
    """A JSON or XML block of several lines as a block of one line, with its pieces and its plain cells at their new places: the lines
    without the white space at their start, with one space after a line that ends with a comma. A block with a line that does not
    start with a sign of the syntax (a further line of a value with a line break) stays as it is."""
    lines = block.text.split("\n")
    if block.layout == "xml" and not all(line.lstrip(" \t").startswith("<") for line in lines):
        return block
    parts: list[str] = []
    places: list[int] = []
    size = 0
    for line in lines:
        rest = line.lstrip(" \t")
        gap = " " if parts and parts[-1].endswith(",") else ""
        places += [size + len(gap)] * (len(line) - len(rest)) + [size + len(gap) + index for index in range(len(rest) + 1)]
        parts.append(gap + rest)
        size += len(gap) + len(rest)
    return moved(block, "".join(parts), places)


def in_file(block: Block, written: str, mark_start: int) -> tuple[Block, str]:
    """A block as it stands in the file of the writer, and the indent that its lines get there.

    Pilot 2: a block with tabs in a file of two spaces, a block at the left margin inside an indented element, a neutral container
    around the fields (35 of 120 read documents had a block that did not fit its file). So:
    - An XML block loses its outer element (unwrapped).
    - A JSON or XML block of several lines takes the indentation unit of the file. Only a line that starts with a sign of the syntax
      moves: a further line of a value with a line break keeps its white space.
    - A JSON or XML block of one line in a file with indented lines is written over several lines (spread): a record of ten fields on
      one line inside a file with one field per line is no real file. A block of several lines in a file that the writer wrote on one
      line goes on that line (on_one_line; live check of round 3: 2 of 3 read JSON files of Haiku).
    - The lines of a block get the indent of the line of the mark (as every inserted text of several lines). An XML mark that the writer
      left at the left margin of an indented file gets the indent of the line above it, and one level more when that line opens an
      element.
    """
    block = unwrapped(block)
    line_start = written.rfind("\n", 0, mark_start) + 1
    before = written[line_start:mark_start]
    indent = before[:len(before) - len(before.lstrip())]
    if block.layout not in TREE_BLOCKS:
        return block, indent

    def of_syntax(rest: str) -> bool:
        return block.layout == "json" or rest.startswith("<")

    file_unit = indent_unit(written.split("\n"))
    block_unit = indent_unit(line for line in block.text.split("\n") if of_syntax(line.lstrip(" \t")))
    if block.layout == "xml" and not before and file_unit:
        above = next((line for line in reversed(written[:line_start].split("\n")) if line.strip()), "")
        indent = above[:len(above) - len(above.lstrip())] + (file_unit if OPENING_TAG.fullmatch(above.strip()) else "")
    if "\n" not in written:
        block = on_one_line(block)
    elif file_unit and "\n" not in block.text:
        block = spread(block, file_unit)
    elif file_unit and block_unit and file_unit != block_unit:
        def lead(space: str, rest: str) -> str:
            levels = len(space) // len(block_unit)
            return file_unit * levels if of_syntax(rest) and space == block_unit * levels else space

        block = moved(block, *relined(block.text, lead))
    return block, indent


def writer_notes(notes: str) -> str:
    """The notes of a document type as the writer sees them: without the sentences that speak about labels (LABEL_TALK). "" when
    nothing is left."""
    return " ".join(sentence for sentence in SENTENCE_END.split(notes) if not LABEL_TALK.search(sentence))


def placeholder_styles(sheet: WideSheet) -> dict[str, str]:
    """The placeholder variations that the document type of the sheet shows (lead decision D15), each with the one style of its marks
    in this document. The style is drawn from the id of the sheet. Empty for every document type that is no template and no redacted copy."""
    return {variation: random.Random(f"{variation} {sheet.id}").choice(styles[sheet.document_type])
            for variation, styles in PLACEHOLDER_STYLES.items() if sheet.document_type in styles}


def shown_variations(sheet: WideSheet) -> list[str]:
    """The writer variations that the prompt shows, and that the Doc lists: those of the sheet without the placeholder variations, then
    the placeholder variations of the document type (placeholder_styles). The sheet builder may give a placeholder variation to any
    document type; the writer side does not show it there."""
    return [variation for variation in sheet.writer_variations if variation not in PLACEHOLDER_STYLES] + list(placeholder_styles(sheet))


def feature_lines(sheet: WideSheet) -> list[str]:
    """One line of the prompt for each variation of shown_variations()."""
    styles = placeholder_styles(sheet)
    return [PLACEHOLDER_WORDING[variation].format(style=styles[variation]) if variation in styles
            else WRITER_WORDING.get(variation, taxonomy.VARIATION[variation].description) for variation in shown_variations(sheet)]


def date_note(sheet: WideSheet) -> str:
    """The lines of the writer prompt about the date of the document: the date, and the pattern of every full date in digits of the sheet
    in words, with the date of the document as the example (lead decision D25). A sheet without a date style (a set that was built
    before the key existed, with no date in digits: check_sheet) gets the date alone."""
    line = f"Date of the document: {sheet.date}\n"
    if not sheet.date_style:
        return line
    example = in_date_style(datetime.date.fromisoformat(sheet.date), sheet.date_style)
    if sheet.date_style == ISO_DATE_STYLE:
        pattern = "the year, the month and the day with a hyphen between them, month and day with two digits (YYYY-MM-DD)"
    else:
        separator = next(char for char in sheet.date_style if not char.isalpha())
        first, second = ("the day, the month", "day and month") if sheet.date_style[0] == "D" else ("the month, the day", "month and day")
        width = "with two digits" if "DD" in sheet.date_style else "without a zero in front (5, not 05)"
        pattern = f"{first} and the year with {SEPARATOR_WORDS[separator]} between them, {second} {width} ({sheet.date_style})"
    return (f"{line}Dates in digits: this document writes every full date in digits in one pattern: {pattern}. In this pattern the date of the document "
            f"is {example}. Every date that you add yourself has this pattern or has its month in words: never a second pattern in digits beside it. Only "
            "a time stamp that a program writes keeps the shape of its format (a log line, a mail header, a field of a data file). A field label "
            f"names a date pattern only when it is this one.\n")


def layout_note(sheet: WideSheet) -> str:
    """The note of the layout of a sheet (LAYOUT_NOTES; PRINTED_ROWS_NOTE for rows of a printed text, PRINTED_CARD_NOTE for a printed
    card or slip of the layout short_text). A chat and a transcript get the speaker and sender labels of the language of the document
    (SPEAKER_WORDS); a document of another language than English is told to use no English label, unless it mixes languages on
    purpose (MIXED_VARIATION)."""
    if sheet.document_type in wide_sheets.PRINTED_ROWS:
        return PRINTED_ROWS_NOTE
    if sheet.document_type in wide_sheets.PRINTED_CARDS:
        return PRINTED_CARD_NOTE
    note = LAYOUT_NOTES[taxonomy.DOCUMENT[sheet.document_type].layout]
    if taxonomy.DOCUMENT[sheet.document_type].layout not in SPEAKER_LAYOUTS:
        return note
    agent, caller, me, you, support, unknown = SPEAKER_WORDS[sheet.lang]
    only = ONLY_THE_LANGUAGE if sheet.lang != ENGLISH and MIXED_VARIATION not in sheet.writer_variations else ""
    return note.format(agent=agent, caller=caller, me=me, you=you, support=support, unknown=unknown, only=only)


def key_note(sheet: WideSheet) -> str:
    """The line of the writer prompt about the keys that the writer adds, on a layout of KEY_LAYOUTS: they have the key language of the
    sheet (WideSheet.key_language; lead decision D18). "" on every other layout."""
    if taxonomy.DOCUMENT[sheet.document_type].layout not in KEY_LAYOUTS:
        return ""
    if sheet.key_language == ENGLISH:
        return "Keys: every key, tag or column name that you add is an English key in the style of the given keys.\n"
    return f"Keys: every key, tag or column name that you add is made of {LANGUAGES[sheet.key_language]} words in the style of the given keys; no English key.\n"


def writer_prompt(sheet: WideSheet) -> str:
    document = taxonomy.DOCUMENT[sheet.document_type]
    if document.layout == "csv" and sheet.blocks:  # the rows are the file: asked for a number of lines, a writer fills comment lines with a letter
        outside = [value.key for value in sheet.values if is_written(value)]
        if outside:  # lead decision D2: every value of a CSV sheet stands in the block
            raise ValueError(f"{sheet.id}: a CSV sheet with a text outside its block: {', '.join(outside)}")
        length = "the block alone"
    else:
        size = f"{sheet.words} words" if document.layout in WORD_LAYOUTS else f"{lines_for(sheet.words)} lines"
        length = f"about {size}{', without the blocks' if sheet.blocks else ''}"
    persons = "\n".join(described_person(sheet, index) for index in range(len(sheet.persons))) or "(none)"
    values = "\n".join(value_lines(sheet, value) for value in sheet.values if value.pieces) or "(none)"
    blocks = "\n".join(block_line(block) for block in sheet.blocks) or "(none)"
    items = "\n".join(item_lines(value) for value in sheet.values if not value.pieces) or "(none)"
    features = "\n".join(f"- {line}" for line in feature_lines(sheet)) or "(none)"
    notes = writer_notes(document.notes)
    notes = f"Notes on this kind of document: {notes}\n" if notes else ""
    return (
        f"Language: {LANGUAGES[sheet.lang]}. Country: {sheet.country}.\n"
        f"Kind of document: {document.name}\n"
        f"Domain: {taxonomy.DOMAIN[document.domain].name}\n"
        f"Layout: {layout_note(sheet)}.\n"
        f"{key_note(sheet)}"
        f"{notes}"
        f"Topic: {sheet.topic}\n"
        f"{date_note(sheet)}"
        f"Length: {length}.\n\n"
        f"PERSONS\n{persons}\n\n"
        f"VALUES (copy each text exactly)\n{values}\n\n"
        f"BLOCKS\n{blocks}\n\n"
        f"ITEMS WITHOUT A LABEL (write each one exactly; they are not personal data)\n{items}\n\n"
        "FEATURES OF THIS DOCUMENT (each line describes how some real documents look: show it in this document; what a line says "
        "about labels is not for you, and the rules about values hold all the same: a text under VALUES stays exactly as given, is never spelled out "
        f"and a number is never written in words)\n{features}"
    )


def squeezed(line: str) -> str:
    """A line without white space, without quote marks, without the bars of a table and without case: how a writer's copy of a header
    row is found."""
    return re.sub(r"[\s|\"']+", "", line).casefold()


def without_written_headers(written: str, sheet: WideSheet) -> str:
    """The written text without the header lines of a block that the writer wrote directly above the mark of that block.

    The program writes the header row, and the prompt says so, but a writer still writes it (6 of 49 CSV documents and 1 of 70
    tables of the pilot had it twice). The lines above the mark go as long as each one is a header line of the block (header_lines).
    """
    for block in sheet.blocks:
        head = {squeezed(line) for line in header_lines(block)} - {""}
        mark = written.find(placeholder(block.key))
        if not head or mark < 0:
            continue
        line_start = start = written.rfind("\n", 0, mark) + 1
        while start > 0:
            above = written.rfind("\n", 0, start - 1) + 1
            if squeezed(written[above:start - 1]) not in head:
                break
            start = above
        written = written[:start] + written[line_start:]
    return written


def carrier_place(written: str, start: int, end: int, value: SheetValue, floor: int) -> tuple[int, int]:
    """Where the text of an inserted value with a carrier goes, when its mark stands at written[start:end].

    The program writes the carrier ('"private_key": "' before the value and '"' after it), and the prompt says so, but a writer
    often writes it around the mark all the same (14 of 27 such values of the pilot). When the whole carrier stands around the
    mark, the place is the carrier with the mark: the carrier then stands once. Raise Rejected when only the last word of the
    part before the value stands before the mark ('private_key = "' + mark): the key or the command would stand twice.
    `floor`: the end of the mark before this one; the place does not reach back over it.
    """
    head, tail = value.text[:value.pieces[0].start], value.text[value.pieces[-1].end:]
    if start - len(head) >= floor and written.endswith(head, 0, start) and written.startswith(tail, end):
        return start - len(head), end + len(tail)
    words = CARRIER_WORD.findall(head)
    line = written[written.rfind("\n", 0, start) + 1:start]
    if words and re.search(re.escape(words[-1]) + BEFORE_MARK, line):
        raise Rejected(f"carrier written twice: {value.entity_type}")
    return start, end


def insert(written: str, sheet: WideSheet) -> tuple[str, dict[Span, str], list[tuple[int, int]], list[tuple[int, int, str]]]:
    """Put the inserted values and the blocks at their marks.

    Returns the final text, the spans of the inserted pieces with their entity types, where each inserted text stands
    (start, end), and where each plain cell of a block stands (start, end, the column of the cell: Block.plain), in the order of
    the text. A text of several lines gets the indent of the line of its mark on every further line; a block goes in as it
    stands in the file of the writer (in_file). What a writer wrote of the inserted text itself is taken out first
    (without_written_headers, carrier_place).
    """
    holders = {block.key: block for block in sheet.blocks} | {value.key: value for value in sheet.values if value.insert}
    written = without_written_headers(written, sheet)
    marks = list(MARK.finditer(written))
    counts = Counter(mark.group(1) for mark in marks)
    for key in holders:
        if counts[key] != 1:
            raise Rejected(f"placeholder {'missing' if counts[key] == 0 else 'twice'}: {key}")
    if set(counts) - set(holders):
        raise Rejected(f"unknown placeholder: {sorted(set(counts) - set(holders))[0]}")
    parts: list[str] = []
    spans: dict[Span, str] = {}
    placed: list[tuple[int, int]] = []
    plain: list[tuple[int, int, str]] = []
    length = end = 0
    for mark in marks:
        holder = holders[mark.group(1)]
        carried = isinstance(holder, SheetValue) and bool(holder.pieces) and has_carrier(holder)
        mark_start, mark_end = carrier_place(written, mark.start(), mark.end(), holder, end) if carried else mark.span()
        before = written[written.rfind("\n", 0, mark_start) + 1:mark_start]
        indent = before[:len(before) - len(before.lstrip())]
        first = ""
        if isinstance(holder, Block):
            holder, indent = in_file(holder, written, mark_start)
            first = "" if before else indent  # a mark at the left margin: the first line of the block gets the indent too
        parts += [written[end:mark_start], first + holder.text.replace("\n", "\n" + indent)]
        start = length + mark_start - end
        for place in [*holder.pieces, *(holder.plain if isinstance(holder, Block) else ())]:
            shift = start + len(first) + len(indent) * holder.text.count("\n", 0, place.start)
            if isinstance(place, Piece):
                spans[Span(shift + place.start, shift + place.end, place.label_class)] = place.entity_type
            else:
                plain.append((shift + place.start, shift + place.end, place.column))
        length, end = start + len(parts[-1]), mark_end
        placed.append((start, length))
    return "".join(parts) + written[end:], spans, placed, plain


def bounded(form: str) -> str:
    """Regular expression of `form` between boundaries: no letter and no digit next to an edge that is a letter or a digit,
    and no combining accent after such an edge ("Jose" + U+0301 is the word "José", not the value "Jose")."""
    return (BEFORE if form[0].isalnum() else "") + re.escape(form) + (AFTER if form[-1].isalnum() else "")


def german_forms(form: str, label_class: str) -> list[str]:
    """Regular expressions of what German grammar makes of a name inside a sentence (for documents in German only).

    A name of a person before a genitive "s": the match is the name without the "s" ("Kaisers Ansprüche"; not "Kaiserslautern").
    The name of an organisation, with the match as written:
    - with other endings on its adjectives: a word that starts with a capital, ends in e, en, er, es or em and is not the last
      word may take each of these endings ("Schweizerische Volkspartei" in "der Schweizerischen Volkspartei");
    - with its head noun in the genitive: the first word that is no such adjective and is a noun of HEAD_NOUN may take "s" or "es"
      ("des Appellationsgerichts Basel-Stadt", "des Deutschen Roten Kreuzes", "des Bundesamtes für Statistik").
    """
    before = BEFORE if form[0].isalnum() else ""
    if label_class == "PERSON_NAME" and form[-1].isalpha():
        return [f"{before}{re.escape(form)}(?={GENITIVE_S.pattern})"]
    if label_class != "ORGANIZATION":
        return []
    words = form.split(" ")
    adjectives = [ADJECTIVE.fullmatch(word) if word[:1].isupper() else None for word in words[:-1]] + [None]
    head = next((index for index, word in enumerate(words) if not adjectives[index] and HEAD_NOUN.fullmatch(word)), None)
    if head is None and not any(adjectives):
        return []
    inflected = [re.escape(found.group(1)) + ADJECTIVE_ENDINGS if found else re.escape(word) for word, found in zip(words, adjectives)]
    if head is not None:
        inflected[head] += GENITIVE_ENDING
    return [before + " ".join(inflected) + (AFTER if form[-1].isalnum() else "")]


def occurrences(text: str, forms: Iterable[str], more: Iterable[str] = ()) -> list[tuple[int, int]]:
    """Where one of the forms stands in the text between boundaries. The longest form wins where two fit.
    `more`: regular expressions of other written forms (german_forms), tried after the forms."""
    pattern = "|".join([*(bounded(form) for form in sorted(set(forms), key=len, reverse=True)), *more])
    return [match.span() for match in re.finditer(pattern, text)]


def inflected(sheet: WideSheet, forms: Iterable[str], label_class: str) -> list[str]:
    """german_forms() of each form, in a German document."""
    return [pattern for form in sorted(forms) for pattern in german_forms(form, label_class)] if sheet.lang == GERMAN else []


def written_forms(string: str, label_class: str, lower: bool) -> set[str]:
    """The forms in which a writer gives a sheet string of a class: as given; a name of a person also in title case and in upper case
    ("traoré" -> "Traoré", "Diaz" -> "DIAZ"), and in lower case in a document without capital letters; the name of an organisation also
    in upper case, as it stands in the head of a letter or a form ("GALWAY CITY COUNCIL": the 3 "value missing: public_body_name"
    rejects of pilot 3 held the name that way)."""
    forms = {string}
    if label_class == "PERSON_NAME":
        forms |= {string.title(), string.upper()}
        if lower:
            forms.add(string.lower())
    elif label_class == "ORGANIZATION":
        forms.add(string.upper())
    return forms


def copies(text: str, sheet: WideSheet, value: SheetValue) -> list[tuple[int, int]]:
    """Where the whole text of a value stands in the document. A value that is a name of a person or of an organisation alone also in
    its capital forms (written_forms); a carrier phrase also with a capital first letter, as at the start of a sentence ("Toma diazepam cuando ...").
    In a German document also a text that ends with a name of a person before a genitive "s", and the name of an organisation
    alone with inflected adjectives (german_forms)."""
    classes = {piece.label_class for piece in value.pieces}
    forms = written_forms(value.text, classes.pop() if len(classes) == 1 and not has_carrier(value) else "", LOWER_CASE_VARIATION in sheet.writer_variations)
    capital = value.text[0].upper()
    if value.pieces and value.pieces[0].start > 0 and len(capital) == 1:
        forms.add(capital + value.text[1:])
    last = value.pieces[-1] if value.pieces else None
    ends_with = last.label_class if last and last.end == len(value.text) and (last.label_class == "PERSON_NAME" or not has_carrier(value)) else ""
    return occurrences(text, forms, inflected(sheet, forms, ends_with))


def without_overlaps(found: dict[Span, str]) -> dict[Span, str]:
    """One label per character: the longer span wins, then the earlier one. Two classes on the same characters reject the document."""
    kept: dict[Span, str] = {}
    for span in sorted(found, key=lambda span: (span.start - span.end, span)):
        clash = next((other for other in kept if span.start < other.end and other.start < span.end), None)
        if clash is None:
            kept[span] = found[span]
        elif (clash.start, clash.end) == (span.start, span.end):
            raise Rejected(f"two labels for one string: {clash.label} and {span.label}")
    return dict(sorted(kept.items()))


def label(text: str, sheet: WideSheet, inserted: dict[Span, str]) -> dict[Span, str]:
    """The spans of the sheet values in the final text, each with its entity type (the rules of wide_types.py, and the two of step 4
    of the module text that go beyond them: a piece inside each copy of its carrier, a labelled title of a carrier only there).

    `inserted` are the spans that insert() gave. Raise Rejected if a required value that the writer copies is absent: a
    labelled value between boundaries, a look-alike anywhere.
    """
    lower = LOWER_CASE_VARIATION in sheet.writer_variations
    found = dict(inserted)
    for value in sheet.values:
        whole = copies(text, sheet, value)
        present = bool(whole) if value.pieces else value.text in text  # a look-alike has no label: it may stand inside a longer string ("v10.9.10")
        if value.required and is_written(value) and not present:
            raise Rejected(f"value missing: {value.entity_type}")
        if not value.pieces:
            continue
        # Each copy of a text with a carrier, or of a text alone under its tag, holds the pieces where the sheet has them, also next to a
        # letter or a digit (the bank code in "{1:F01QWERUS33AXXX...}"). A placed value without a carrier is labelled only where code put it,
        # and the title of a heading name only inside a copy of the heading (is_copy_only).
        in_copies = has_carrier(value) or under_its_tag(sheet, value)
        for piece in value.pieces:
            places = [(start + piece.start, start + piece.end) for start, _ in whole] if in_copies else []
            if not is_placed(value) and not is_copy_only(value, piece):
                forms = written_forms(value.text[piece.start:piece.end], piece.label_class, lower)
                places += occurrences(text, forms, inflected(sheet, forms, piece.label_class))
            for start, end in places:
                found.setdefault(Span(start, end, piece.label_class), piece.entity_type)
        first = value.pieces[0]
        for form in value.forms:
            forms = written_forms(form, first.label_class, lower)
            for start, end in occurrences(text, forms, inflected(sheet, forms, first.label_class)):
                found.setdefault(Span(start, end, first.label_class), first.entity_type)
    return without_french_titles(text, sheet, merged_names(text, sheet, without_overlaps(found)))


def merged_names(text: str, sheet: WideSheet, found: dict[Span, str]) -> dict[Span, str]:
    """Two PERSON_NAME spans of one person with only a space, or a comma and a space, between them become one span.

    A sheet that gives the given name and the surname as two values, and a writer that puts them next to each other, make one
    name in the text ("A: Peppino Agnelli", "Moreno, Julia"): two spans there would teach a model to cut a full name.
    The person of a span is the person of the sheet values that hold its text as a name or a form; spans of two persons, and
    spans that the sheet gives to no person, stay apart.
    """
    owners: dict[str, set[int]] = defaultdict(set)
    for value in sheet.values:
        if value.person is not None:
            names = [value.text[piece.start:piece.end] for piece in value.pieces if piece.label_class == "PERSON_NAME"]
            for name in names + (value.forms if names else []):
                owners[fold(name)[0]].add(value.person)
    merged: dict[Span, str] = {}
    last: Span | None = None
    for span, entity_type in found.items():
        one_name = (last is not None and span.label == last.label == "PERSON_NAME" and text[last.end:span.start] in BETWEEN_NAMES
                    and owners[fold(text[last.start:last.end])[0]] & owners[fold(text[span.start:span.end])[0]])
        if one_name:
            del merged[last]
            span, entity_type = Span(last.start, span.end, "PERSON_NAME"), FULL_NAME_TYPE
        merged[span] = entity_type
        last = span
    return merged


def without_french_titles(text: str, sheet: WideSheet, found: dict[Span, str]) -> dict[Span, str]:
    """In a French document a PERSON_NAME span that starts with "M. " starts after it: "M. Hoffmann" reads as Monsieur Hoffmann,
    also when the sheet made the string from the initial of a given name, and a title stays outside every span (taxonomy)."""
    if sheet.lang != FRENCH:
        return found
    return {Span(span.start + len(FRENCH_TITLE), span.end, span.label)
            if span.label == "PERSON_NAME" and text.startswith(FRENCH_TITLE, span.start) and span.end > span.start + len(FRENCH_TITLE) else span: entity_type
            for span, entity_type in found.items()}


def other_spellings(string: str) -> set[str]:
    """`string` as other notations write it: doubled backslash, URL-encoded, JSON-escaped."""
    spellings = {
        string.replace("\\", "\\\\"), urllib.parse.quote(string, safe=""), urllib.parse.quote(string), urllib.parse.quote_plus(string),
        json.dumps(string)[1:-1], json.dumps(string, ensure_ascii=False)[1:-1],
    }
    return spellings - {string}


def check_shape(written: str, sheet: WideSheet) -> None:
    """Raise Rejected for a text on one line that is long or holds a written-out '\\n' (the two characters, which a writer
    sometimes puts in place of every line break), for a text that repeats a word of the prompt about labels ("Lotto: look-alike,
    non riportato"), and for a text under half the requested length. The length is not checked
    on a sheet with a block: the block is the body of the document and the writer adds a few lines around it."""
    layout = taxonomy.DOCUMENT[sheet.document_type].layout
    words = len(written.split())
    if "\n" not in written and (words >= (120 if layout in PARAGRAPH_LAYOUTS else 40) or "\\n" in written):
        raise Rejected("no line breaks")
    told = PROMPT_WORDS.search(written)
    if told and not any(told.group() in value.text for value in sheet.values):
        raise Rejected(f"word of the prompt in the text: {told.group()}")
    if sheet.words >= 100 and not sheet.blocks:
        if layout in WORD_LAYOUTS:
            got, wanted = words, sheet.words
        else:
            got, wanted = sum(1 for line in written.splitlines() if line.strip()), lines_for(sheet.words)
        if got < 0.5 * wanted:
            raise Rejected("too short")


def check_placeholders(written: str, sheet: WideSheet) -> None:
    """Raise Rejected for a template mark that the prompt did not ask for (lead decision D15), in the layouts of PLACEHOLDER_LAYOUTS:
    {{name}}, a run of X or <NAME> in a document type that is no template, or in another style than the one of this document
    (placeholder_styles). A text of the sheet is no mark (a partly masked number "XXXX XXXX 4417")."""
    if taxonomy.DOCUMENT[sheet.document_type].layout not in PLACEHOLDER_LAYOUTS:
        return
    asked = " ".join(placeholder_styles(sheet).values())
    for value in sheet.values:
        for string in (value.text, *value.forms):
            written = written.replace(string, " " * len(string))
    for shape in PLACEHOLDER_SHAPES.values():
        found = shape.search(written)
        if found and not shape.search(asked):
            raise Rejected(f"placeholder in the text: {found.group()}")


def check_double_labels(text: str, sheet: WideSheet) -> None:
    """Raise Rejected where a field label stands right before the field label of a sheet value, in the layouts of DOUBLE_LABEL_LAYOUTS:
    "Historial laboral: Situación profesional: ama de casa" (wide_pilot2-es-000057), "legal standing: status: adult ward of court"
    (en-000119). The writer put a label of its own before a phrase that brings its label, or before the cue (15 of 1,103 accepted
    documents of pilot 2). The label of a value: the start of its text when a colon ends it, else its cue before a colon."""
    if taxonomy.DOCUMENT[sheet.document_type].layout not in DOUBLE_LABEL_LAYOUTS:
        return
    for value in sheet.values:
        if not value.pieces or not is_written(value):
            continue
        own_label = OWN_LABEL.fullmatch(value.text[:value.pieces[0].start])
        cue = re.compile(re.escape(value.cue) + r"[ \t]*:[ \t]*$", re.IGNORECASE) if value.cue else None
        for start, _ in copies(text, sheet, value):
            before = text[text.rfind("\n", 0, start) + 1:start]
            label = None if own_label else cue.search(before) if cue else None
            if not own_label and not label:
                continue
            if LABEL_BEFORE.search(before[:label.start()] if label else before):
                raise Rejected(f"two labels before one value: {value.entity_type}")


def in_mail_head(text: str, line_start: int) -> bool:
    """True if the line that starts at line_start is a header line of a mail (MAIL_HEADER) with another header line directly above or below it."""
    if not MAIL_HEADER.match(text, line_start):
        return False
    above = text.rfind("\n", 0, max(line_start - 1, 0)) + 1
    line_end = text.find("\n", line_start)
    return above < line_start and bool(MAIL_HEADER.match(text, above)) or line_end >= 0 and bool(MAIL_HEADER.match(text, line_end + 1))


def speakers(sheet: WideSheet) -> frozenset[str]:
    """The sender and speaker labels that the prompt of a chat or a transcript of this sheet allows (LAYOUT_NOTES): the role words of the
    language of the sheet (SPEAKER_WORDS) and the names of its persons (the given name, the family name, both)."""
    names = {name for person in sheet.persons for name in (person.given, person.family, f"{person.given} {person.family}")}
    return frozenset({*SPEAKER_WORDS[sheet.lang], *names})


def first_turn(text: str, known: frozenset[str]) -> int | None:
    """Where the first turn of a chat or a transcript starts. A line is a turn when its sender or speaker label (SPEAKER_LABEL, after the
    time stamp) stands at the start of another line too, or is a label that the sheet knows (`known`: speakers), or stands after a time
    stamp ("[09:30] Bot: welcome" of a sender that speaks once: a line of the head has no time stamp). None for a text with less than
    two lines of a repeated or a known label, and for a text whose only such lines stand in its head: a text of one speaker (a
    voicemail or a dictation, also with "Caller: ..." and "Agent: ..." in its head) and a text without labels.

    A line of the head that names a speaker of the turns below ("Interviewer: Dr. Kern" above "Datum: 16.06.2022") is no turn: the
    first block of lines (up to the first empty line) is the head when it is short (HEAD_LINES, HEAD_LINE_LENGTH) and holds no label
    twice and no time stamp before a label. A known label stands in a head only under a first line without a label, a title ("Call
    transcript", then "Agent: Maria Lopez"): a first block that starts with a known speaker is a turn ("Me: did you get it?").

    Not told apart: a turn without a time stamp of a speaker that speaks once and that the sheet does not know, and a field line of
    the head ("Anna: hi" and "Channel: HR Leave Requests", wide_pilot3-en-000013). Both count as the head, so a form label right
    after such turns passes.
    """
    starts = [0] + [found.end() for found in re.finditer(r"\n", text)]
    stamps = [BEFORE_SPEAKER.match(text, start).end() for start in starts]
    labels = [found.group(1) if found else "" for found in (SPEAKER_LABEL.match(text, stamp) for stamp in stamps)]
    stamped = [bool(label) and any(map(str.isdigit, text[start:stamp])) for start, stamp, label in zip(starts, stamps, labels)]
    counts = Counter(labels)
    spoken = [bool(label) and (counts[label] > 1 or label in known) for label in labels]
    if sum(spoken) < 2:
        return None
    head = text.count("\n", 0, text.find("\n\n")) + 1 if "\n\n" in text else 0  # the lines of the first block
    named = [label for label in labels[:head] if label]
    is_head = (head <= HEAD_LINES and all(len(line) <= HEAD_LINE_LENGTH for line in text.split("\n")[:head])
               and len(set(named)) == len(named) and (not labels[0] or not known & set(named)) and not any(stamped[:head]))
    return next((start for start, turn, stamp in list(zip(starts, spoken, stamped))[head if is_head else 0:] if turn or stamp), None)


def in_head(text: str, line_start: int, layout: str, known: frozenset[str]) -> bool:
    """True if the line that starts at line_start stands in the head of the document. In a chat or a transcript with turns: every line
    before the first turn (first_turn; `known`: the speaker labels that the sheet knows, speakers). Else: the first block of lines, up
    to the first empty line, when text follows it, the block has HEAD_LINES lines at most and no line of it is longer than
    HEAD_LINE_LENGTH characters. A date line there ("Date: 06-24-2023" under the first line of a dictated letter) is a part of the
    head, not a form field in running text."""
    turn = first_turn(text, known) if layout in SPEAKER_LAYOUTS else None
    if turn is not None:
        return line_start < turn
    block_end = text.find("\n\n")
    lines = text[:max(block_end, 0)].split("\n")
    return line_start < block_end and bool(text[block_end:].strip()) and len(lines) <= HEAD_LINES and max(map(len, lines)) <= HEAD_LINE_LENGTH


def form_label(value: SheetValue) -> str:
    """The field label that the text of a sheet value brings itself, with its colon: "Status:" of "Status: single". "" for a text without one."""
    head = value.text[:value.pieces[0].start] if value.pieces else ""
    return head.strip() if OWN_LABEL.fullmatch(head) else ""


def check_sheet_cues(sheet: WideSheet) -> None:
    """Raise Rejected, before any model call, for a sheet of running text, speech or messages (SENTENCE_LAYOUTS) with a value whose text
    is a form field ("Instagram: merv_menzel", "creencia: racionalista"): the writer must copy the text, so the document would hold a
    form label in running text (lead decision D24). The sheet builder must not give such a text on these layouts; until it does not
    (6.2% of the sheets of these layouts on a plan of 1,200 at the start of round 4), the sheet is counted as a reject of its own reason."""
    if taxonomy.DOCUMENT[sheet.document_type].layout in SENTENCE_LAYOUTS:
        for value in sheet.values:
            if value.pieces and is_written(value) and value.required and form_label(value):
                raise Rejected(f"sheet text with a form label for running text: {value.entity_type}")


def check_form_cues(text: str, sheet: WideSheet) -> None:
    """Raise Rejected (lead decision D24) for a document of running text, speech or messages (SENTENCE_LAYOUTS) that holds a sheet value as a
    form field: the value stands right after its field label and a colon ("Web address: http://lena-brandt.example" in a dating profile).
    The field label of a value: its cue, a field label of its entity type in the pools of the makers (pool_labels), or the label that the
    text of the value brings itself (form_label). A header line in the head of a mail is no form field (in_mail_head), and no more a line
    of the head of the document (in_head). The label at the start of a line of a chat or a transcript that goes on after the value is the
    sender or the speaker (SPEAKER_LAYOUTS), and a value of a block or an inserted value stands where code put it."""
    layout = taxonomy.DOCUMENT[sheet.document_type].layout
    if layout not in SENTENCE_LAYOUTS:
        return
    known = speakers(sheet)
    for value in sheet.values:
        if not value.pieces or not is_written(value):
            continue
        labels = sorted({value.cue, *pool_labels(value.entity_type, sheet)} - {""}, key=len, reverse=True)
        label = re.compile(rf"{BEFORE}(?:{'|'.join(map(re.escape, labels)) or NO_MATCH}){BEFORE_VALUE}", re.IGNORECASE)
        for start, end in copies(text, sheet, value):
            line_start = text.rfind("\n", 0, start) + 1
            found = label.search(text, line_start, start)
            speaker = (layout in SPEAKER_LAYOUTS and found is not None and BEFORE_SPEAKER.match(text, line_start).end() == found.start()
                       and TURN_GOES_ON.match(text, end) is not None)
            if (form_label(value) or found and not speaker) and not in_mail_head(text, line_start) and not in_head(text, line_start, layout, known):
                raise Rejected(f"form label in running text: {value.entity_type}")


def check_file(text: str, sheet: WideSheet, after_post: bool) -> None:
    """Raise Rejected for a document of a data-file layout (FILE_LAYOUTS) that does not parse as a whole (file_problem).
    The check runs on the text with its blocks, and again after the post transforms: a transform must leave a data file valid."""
    layout = taxonomy.DOCUMENT[sheet.document_type].layout
    if layout in FILE_LAYOUTS:
        problem = file_problem(text, layout, sheet.blocks[0].text if sheet.blocks else text)
        if problem:
            raise Rejected(f"file does not parse{' after a post transform' if after_post else ''}: {layout}: {problem}")


def check_marks(text: str, sheet: WideSheet, placed: Iterable[tuple[int, int]]) -> None:
    """Raise Rejected if a mark of the sheet stands in the text as a word of its own: the mark of a person ("Affected user: P1"),
    or the key of a block or of an inserted value without its brackets ("see B1 lines").

    These are the keys that the writer sees: the key of a value that the writer copies is not in the prompt. A mark inside a
    text of the sheet (a value, a look-alike, a block: `placed`) is a real code. A real code of the writer that is spelled like
    a mark of the sheet (the language level B1 in a document with the block B1) rejects the document too: 1 of 498 texts.
    """
    marks = [f"P{index + 1}" for index in range(len(sheet.persons))] + [block.key for block in sheet.blocks] + [value.key for value in sheet.values if value.insert]
    if not marks:
        return
    of_sheet = list(placed)
    for string in {string for value in sheet.values if value.block is None and not value.insert for string in (value.text, *value.forms)}:
        of_sheet += [match.span() for match in re.finditer(re.escape(string), text)]
    for mark in re.finditer(rf"{BEFORE}(?:{'|'.join(marks)}){AFTER}", text):
        if not any(start <= mark.start() and mark.end() <= end for start, end in of_sheet):
            raise Rejected(f"sheet mark in the text: {mark.group()}")


def check_blocks(text: str, sheet: WideSheet) -> None:
    """Raise Rejected if a header row of a block stands in the text more often than the blocks hold it: the writer wrote the head
    of the table or of the CSV file a second time, at a place where insert() does not take it out."""
    in_text = Counter(squeezed(line) for line in text.split("\n"))
    in_blocks = Counter(squeezed(line) for block in sheet.blocks for line in block.text.split("\n"))
    for block in sheet.blocks:
        for line in header_lines(block):
            if LETTER.search(line) and in_text[squeezed(line)] > in_blocks[squeezed(line)]:
                raise Rejected(f"header row of a block twice: {block.key}")


def hl7_cue_present(text: str, start: int, end: int, cue: str) -> bool:
    """True if text[start:end] stands where a cue of an HL7 v2 message says (HL7_CUE). "PID-3", "PID.3": in field 3 of a line that starts
    with "PID|"; the fields stand between "|", and in the MSH segment the first "|" is field 1 itself. "PID-3 MR": the value starts a
    repetition of that field (the repetitions stand between "~"), is the whole first component (the components stand between "^") and
    the identifier type MR is the type code of the same repetition (HL7_TYPE_COMPONENT): "5668579^^^MR", "5668579^^^HOSP^MR". False
    for a cue of another form (a word, a data type)."""
    found = HL7_CUE.fullmatch(cue)
    line_start = max((end.end() for end in HL7_SEGMENT_END.finditer(text, 0, start)), default=0)
    if not found or not text.startswith(found[1] + "|", line_start) or text.count("|", line_start, start) + (found[1] == "MSH") != int(found[2]):
        return False
    if found[3] is None:
        return True
    components = HL7_REPETITION_REST.match(text, end).group().split("^")
    type_code = components[min(HL7_TYPE_COMPONENT, len(components) - 1)] if len(components) > HL7_SHORT_TYPE_COMPONENT else ""
    return text[start - 1] in "|~" and not components[0] and found[3] == type_code


def check_labels(text: str, sheet: WideSheet, spans: Iterable[Span], placed: Iterable[tuple[int, int]]) -> None:
    """Raise Rejected where the labels of the sheet values cannot be complete or lack their evidence.

    `placed`: where code put a block or an inserted value (insert). Such a text holds no value without a label: what stands
    there outside the pieces is a field name, a header ("País de origem" beside the surname Pais) or a look-alike.

    For each labelled string of a closed class and each form: a placed value that stands outside its carrier without
    a label; the string without a label in another case, without accents, with a doubled backslash, URL-encoded or
    JSON-escaped; the string of GLUED_MIN_LENGTH characters or more inside a longer word. Then the given name, the
    surname and each longer word of them of every person of the sheet, where it stands without a label with a capital
    letter (in any case in a document without capitals): the writer shortened a name. Then the cue of each value
    whose class shows only by its cue: it must stand in the line of one copy of the value, or, in a table, above it
    in the same block of lines, or, in a dialogue, in the line before it (the question that the value answers). The
    cue of a value in a block is written by the block. In an HL7 message a cue that names a field ("PID-3 MR") is there when
    the value stands in that field (hl7_cue_present): the words of such a cue stand in no real message.

    A name of one word that is also an ordinary word of the language (ordinary_words, and the ordinary words of the sheet) may
    stand as that word: in lower case, as a word of running text, in a document that writes names with capitals ("la dame à
    côté" beside the surname Côté). The same word with a capital or with other accents ("María" for the sheet name "Maria"),
    inside a login or an address ("rose.baker"), or a word that is no ordinary word, still rejects the document.
    """
    spans = list(spans)
    covered = [False] * len(text)
    titles = [(span.start - len(FRENCH_TITLE), span.start) for span in spans
              if sheet.lang == FRENCH and span.label == "PERSON_NAME" and text.endswith(FRENCH_TITLE, 0, span.start)]  # without_french_titles
    for start, end in [(span.start, span.end) for span in spans] + list(placed) + titles:
        covered[start:end] = [True] * (end - start)

    def free(start: int, end: int) -> bool:
        return any(not covered[position] and not text[position].isspace() for position in range(start, end))

    folded, origin = fold(text)
    lower = LOWER_CASE_VARIATION in sheet.writer_variations

    def in_any_case(string: str) -> list[tuple[int, int]]:
        return [(origin[match.start()], origin[match.end() - 1] + 1) for match in re.finditer(bounded(fold(string)[0]), folded)]

    def ordinary_word(start: int, end: int) -> bool:
        return stands_as_word(text, sheet, start, end)

    for value in sheet.values:
        strings = [(value.text[piece.start:piece.end], piece.label_class) for piece in value.pieces if piece.label_class in CLOSED_CLASSES]
        if value.pieces and value.pieces[0].label_class in CLOSED_CLASSES:
            strings += [(form, value.pieces[0].label_class) for form in value.forms]
        for string, label_class in strings:
            if is_placed(value) and any(free(start, end) for start, end in occurrences(text, [string])):
                raise Rejected(f"placed value outside its carrier: {value.entity_type}")
            if len(string) >= VARIANT_MIN_LENGTH:
                in_other_spelling = [match.span() for spelling in other_spellings(string) for match in re.finditer(re.escape(spelling), text)]
                may_be_a_word = label_class == "PERSON_NAME"
                if any(free(start, end) and not (may_be_a_word and ordinary_word(start, end)) for start, end in in_any_case(string) + in_other_spelling):
                    raise Rejected(f"unlabelled variant: {value.entity_type}")
            if len(string) >= GLUED_MIN_LENGTH and any(free(match.start(), match.end()) for match in re.finditer(re.escape(string), text)):
                raise Rejected(f"value glued to a word: {value.entity_type}")

    for person in sheet.persons:
        names = {person.given, person.family, *(word for word in f"{person.given} {person.family}".split() if len(word) >= NAME_WORD_MIN_LENGTH)}
        for name in names:
            if len(name) >= VARIANT_MIN_LENGTH and any(free(start, end) and (lower or text[start].isupper()) for start, end in in_any_case(name)):
                raise Rejected(f"unlabelled name of a person: {person.role}")

    layout = taxonomy.DOCUMENT[sheet.document_type].layout
    header_counts = layout in HEADER_LAYOUTS or "table_header_only" in sheet.writer_variations
    hl7 = SYNTAX_FILES.get(sheet.document_type) == HL7_SYNTAX
    for value in sheet.values:
        if not (value.pieces and value.cue and value.block is None and taxonomy.ENTITY[value.entity_type].evidence == "cue"):
            continue
        cue = fold(value.cue)[0]
        labels = re.compile("|".join(bounded(fold(label)[0]) for label in pool_labels(value.entity_type, sheet)) or NO_MATCH)
        for start, end in copies(text, sheet, value):
            line_start = text.rfind("\n", 0, start) + 1
            line_end = text.find("\n", end) if "\n" in text[end:] else len(text)
            if header_counts:
                above = text[text.rfind("\n\n", 0, line_start) + 1:line_start]
            elif layout in DIALOGUE_LAYOUTS or layout in LINE_ABOVE_LAYOUTS:
                above = text[text.rfind("\n", 0, max(line_start - 1, 0)) + 1:line_start]
            else:
                above = ""
            near = fold(above + text[line_start:start])[0] + "\n" + fold(text[end:line_end])[0]
            if cue in fold(above + text[line_start:line_end])[0] or labels.search(near) or hl7 and hl7_cue_present(text, start, end, value.cue):
                break
        else:
            raise Rejected(f"cue missing: {value.entity_type}")


def check_fop_lines(text: str, sheet: WideSheet, spans: Iterable[Span]) -> None:
    """Raise Rejected for a PNR whose line of the form of payment goes on after its last span (item 5 of the final step). The sheet gives
    the whole form of payment ("CCVI4138074276006808/0929": the card number and the expiry are its pieces), and the line ends there. A
    tail is a field that no label covers: an expiry, the stub of one or an approval code ("/EXP", "/EXP0829", " EXP 1128", "/N123").
    The line of the form of payment: from FOP between boundaries to the end of its line (FOP_LINE), with a span in it. Its last span
    is the last span of the form of payment (FOP_CLASSES), so that another value of the sheet later on the line hides no tail
    ("FOP CCVI4138074276006808/0929/CVV 123 K7XQ2M"); on a line without such a span it is the last span of any value. Each expiry
    (FOP_END_CLASS) ends a form of payment, so a second copy on the line hides no tail either: only white space stands between an
    expiry and the next span of a form of payment ("FOP CCVI4138074276006808/0929/CVV 123 CCVI4138074276006808/0929"; the card code
    of the second copy is such a text, so a FOP line holds one form of payment). A line without a span after FOP ("FOP CASH") and a
    sheet of another syntax are not checked."""
    if SYNTAX_FILES.get(sheet.document_type) != PNR_SYNTAX:
        return
    spans = list(spans)
    for line in FOP_LINE.finditer(text):
        on_line = [span for span in spans if line.start() <= span.start and span.end <= line.end()]
        if not on_line:
            continue
        payment = [span for span in on_line if span.label in FOP_CLASSES]
        ends = {span.end for span in payment if span.label == FOP_END_CLASS} | {max(span.end for span in payment or on_line)}
        for end in ends:
            following = min((span.start for span in payment if span.start >= end), default=line.end())
            if text[end:following].strip():
                raise Rejected("text after the last span of a FOP line")


def named_in_place(text: str, sheet: WideSheet) -> list[str]:
    """The entity types of the document numbers in the place of their name (decision D40 N2; in_place_values) that the text names all
    the same: a field label of the entity type (pool_labels), or the name of the document in such a label (document_names), stands in
    the NAMING_REACH characters before a copy of the number ("passport number L8065620" and "my passport is L8065620" where the sheet
    asks for "a copy of your L8065620"). A naming word after the value is not counted ("L8065620 is my passport number").

    Such a text is no reject (item S6 of batch 5: the span on the number was right in 17 of 17 such rejects of pilot 5, 14 of them by
    the Sonnet writer on 33 sheets): the document does not show the variation, and generate() leaves it out of meta["variations"]."""
    named = []
    for value in in_place_values(sheet):
        names = pool_labels(value.entity_type, sheet)
        words = re.compile("|".join(bounded(fold(name)[0]) for name in [*(name for name in names if len(name) > ACRONYM_LENGTH), *document_names(names)]) or NO_MATCH)
        acronyms = re.compile("|".join(bounded(name) for name in names if len(name) <= ACRONYM_LENGTH) or NO_MATCH)
        befores = [text[max(start - NAMING_REACH, 0):start] for start, _ in copies(text, sheet, value)]
        if any(words.search(fold(before)[0]) or acronyms.search(before) for before in befores):
            named.append(value.entity_type)
    return named


def stands_as_word(text: str, sheet: WideSheet, start: int, end: int) -> bool:
    """True if text[start:end] stands as an ordinary word of the language and not as a name: a word of ordinary_words() or an ordinary
    word of the sheet, in lower case, as a word of running text, in a document that writes names with capitals."""
    word = text[start:end]
    ordinary = ordinary_words(sheet.lang) | {fold(value.text)[0] for value in sheet.values if is_name_word(value)}
    return (LOWER_CASE_VARIATION not in sheet.writer_variations and word.islower() and fold(word)[0] in ordinary
            and bool(WORD_BEFORE.search(text[max(start - 1, 0):start]) and WORD_AFTER.match(text, end)))


def check_url_spans(text: str, spans: Iterable[Span]) -> None:
    """Raise Rejected for a span of a web address that leaves a part of the address outside: "://" or "www." right before it, or a path,
    a query or a fragment right after it. The writer put a scheme or a path around a value of the sheet ("https://" before
    "www.northernlights.example/about-us", "www.software-soluciones.com" + "/contacto"): 3 of 1,103 accepted documents of pilot 2."""
    for span in spans:
        if span.label in URL_CLASSES and (URL_HEAD.search(text[max(span.start - 4, 0):span.start]) or URL_REST.match(text, span.end)):
            raise Rejected(f"web address cut by its label: {text[span.start:span.end]}")


def is_address(string: str) -> bool:
    """True for a valid IPv4 or IPv6 address that names a host or a network: no address that is never labelled (taxonomy), no netmask."""
    try:
        ipaddress.ip_address(string)
    except ValueError:
        return False
    if string in NEVER_LABELLED:
        return False
    try:
        ipaddress.ip_network(f"0.0.0.0/{string}")  # the string is a netmask: 255.255.255.0
    except ValueError:
        return True
    return False


def check_addresses(text: str, sheet: WideSheet, spans: Iterable[Span], placed: Iterable[tuple[int, int]]) -> None:
    """Raise Rejected for a valid IP address without a label (lead decision D17), also before a prefix length ("10.8.0.0/16") or a port.

    IP_ADDRESS is masked by default and every valid address has the label, so an address that the writer invented must not pass
    (4 of 1,103 accepted documents of pilot 2 held a network range of the writer; the reviewers reported none). No reject for an
    address that the taxonomy never labels (127.0.0.1, 8.8.8.8, a netmask), inside a span of any class (a URL), inside a text that
    code placed (`placed`: a block, an inserted value) or inside a look-alike of the sheet (a version number of four parts).
    """
    covered = [(span.start, span.end) for span in spans] + list(placed)
    covered += [match.span() for value in sheet.values if not value.pieces for match in re.finditer(re.escape(value.text), text)]
    for match in [*IPV4.finditer(text), *IPV6.finditer(text)]:
        if is_address(match.group()) and not any(start <= match.start() and match.end() <= end for start, end in covered):
            raise Rejected(f"IP address without a label: {match.group()}")


def check_fillers(text: str, sheet: WideSheet, spans: Iterable[Span], placed: Iterable[tuple[int, int]]) -> None:
    """Raise Rejected (lead decision D26) for a log whose lines repeat a field that holds nothing (FILLER_FIELD on FILLER_LINES lines or
    more and on FILLER_SHARE of the lines: "host=localhost user=- session=-"), and for a configuration file that shows a secret of the
    sheet in clear and holds a variable in place of another value ("${DB_HOST}" beside a clear password). A variable inside a text of
    the sheet (a value, a look-alike, a block: `placed`) is a text of the file."""
    layout = taxonomy.DOCUMENT[sheet.document_type].layout
    if layout == "log":
        lines = [line for line in text.split("\n") if line.strip()]
        fillers = [found.group() for line in lines for found in [FILLER_FIELD.search(line)] if found]
        if len(fillers) >= max(FILLER_LINES, FILLER_SHARE * len(lines)):
            raise Rejected(f"filler field on the lines of a log: {Counter(fillers).most_common(1)[0][0]}")
    if layout == "config" and any(span.label in SECRET_CLASSES for span in spans):
        of_sheet = list(placed) + [match.span() for value in sheet.values if is_written(value) for match in re.finditer(re.escape(value.text), text)]
        for variable in FILE_VARIABLE.finditer(text):
            if not any(start <= variable.start() and variable.end() <= end for start, end in of_sheet):
                raise Rejected(f"variable beside a secret in clear: {variable.group()}")


def pool_labels(entity_type: str, sheet: WideSheet) -> tuple[str, ...]:
    """The field labels of an entity type in the language and the country of the sheet, from the pools of the makers: each one is a
    cue that a maker gives to a value of this type, so it shows the class like the cue of the sheet ("Mot de passe" for the cue
    "password", "Utilizador" for "user"). Empty when the pools list no label for the type there."""
    try:
        return field_labels(entity_type, sheet.lang, sheet.country)
    except KeyError:
        return ()


def document_names(labels: Iterable[str]) -> tuple[str, ...]:
    """The names of a document in the field labels of its number: each label without its number word (NUMBER_WORD) and without the
    small words that tied the two ("Numéro de la carte" -> "carte"), when the label had a number word and DOCUMENT_NAME_LENGTH
    characters or more are left. In the order of the labels, each name once."""
    names = []
    for label in labels:
        name = NAME_END.sub("", NAME_START.sub("", NUMBER_WORD.sub("", label)))
        if name != label and len(name) >= DOCUMENT_NAME_LENGTH:
            names.append(name)
    return tuple(dict.fromkeys(names))


def cut_address(text: str, spans: Iterable[Span], inserted: Iterable[Span]) -> bool:
    """True if a street address that the writer wrote is followed, on the same or the next line, by a postal code or
    a place (a town, a region or a country: the LOCATION family) that is not part of its span: the address goes on after its
    label (rule 3 of the train_v0 repair)."""
    spans, placed_by_code = sorted(spans), set(inserted)
    place_starts = {span.start for span in spans if span.label == "POSTAL_CODE" or taxonomy.family(span.label) == "LOCATION"}
    for span in spans:
        if span.label == "STREET_ADDRESS" and span not in placed_by_code:
            after = AFTER_STREET.match(text, span.end).end()
            if after in place_starts or POSTAL_CODE_SHAPE.match(text, after):
                return True
    return False


def never_labelled_url(string: str) -> bool:
    """True for a URL that names no host: its host is an address that is never labelled (http://127.0.0.1/sync), localhost, or a
    variable of a script or a template (https://$HOST/api, http://${API_HOST}:8080, https://{tenant}.app/login)."""
    if not URL.fullmatch(string):
        return False
    host = URL_HOST.match(string).group(1).strip("[]")
    return host in NEVER_LABELLED or host.lower() == "localhost" or bool(VARIABLE.search(host))


def label_urls(text: str, sheet: WideSheet, spans: Iterable[Span]) -> dict[Span, str]:
    """The URLs that the writer added, as spans of the class URL with their entity type.

    A writer adds the URL of a code system, a namespace or a service to a file (a FHIR bundle, an XML header), and URL is a
    closed class. So every http, https or www URL that stands outside every span gets the label URL; the punctuation after
    it stays outside. No label for a URL whose host is never labelled (never_labelled_url), and none for a URL that touches a
    span: the reviewers judge those. Raise Rejected for a URL that holds a name, a login or an e-mail address of a person of the
    sheet, also URL-encoded, in another case or with its own label: it is the page or the profile of that person, which the
    sheet does not list. A URL inside one span is a value of the sheet and stays as it is, and so does a URL that is made of
    texts of the sheet side by side with only separators between them ("https://shop.example/contact" + "?mail=anne%40post.example",
    2 of the 3 such rejects of pilot 2).

    The same holds for the Host header of an HTTP request (HOST_HEADER): its public domain name gets the label URL with the
    entity type HOST_TYPE. A domain of a network (INTERNAL_LABELS) and a host that touches a span get no label.
    """
    spans = list(spans)
    strings = {word for person in sheet.persons for word in f"{person.given} {person.family}".split()}
    for value in sheet.values:
        for piece in value.pieces:
            if piece.label_class in PERSONAL_IN_URL:
                names = [value.text[piece.start:piece.end], *value.forms] if piece.label_class == "PERSON_NAME" else []
                strings |= {word for name in names for word in name.split()} or {value.text[piece.start:piece.end]}
    personal = {fold(string)[0] for string in strings if len(string) >= NAME_WORD_MIN_LENGTH}
    of_sheet = [(span.start, span.end) for span in spans] + [place for value in sheet.values if value.pieces for place in copies(text, sheet, value)]
    found: dict[Span, str] = {}
    for match in URL.finditer(text):
        url = match.group().rstrip(URL_TAIL)
        start, end = match.start(), match.start() + len(url)
        if not URL_HOST.match(url).group(1) or never_labelled_url(url) or any(span.start <= start and end <= span.end for span in spans):
            continue
        if not "".join(text[position] for position in range(start, end) if not any(first <= position < last for first, last in of_sheet)).strip(URL_SEPARATORS):
            continue  # texts of the sheet side by side
        plain = fold(urllib.parse.unquote(url))[0]
        if any(string in plain for string in personal):
            raise Rejected("URL with a name or a login of a person of the sheet")
        if not any(span.start < end and start < span.end for span in spans):
            found[Span(start, end, taxonomy.ENTITY[URL_TYPE].label_class)] = URL_TYPE
    for match in HOST_HEADER.finditer(text):
        start, end = match.span(1)
        host = fold(match.group(1))[0]
        if INTERNAL_LABELS & set(host.split(".")) or any(span.start < end and start < span.end for span in [*spans, *found]):
            continue
        if any(string in host for string in personal):
            raise Rejected("URL with a name or a login of a person of the sheet")
        found[Span(start, end, taxonomy.ENTITY[HOST_TYPE].label_class)] = HOST_TYPE
    return dict(sorted(found.items()))


def plain_date(report: dict, text: str, layout: str) -> bool:
    """True for a reviewer report of a full date, alone or with words around it ("Fecha: 26/07/2025"), in a class of DATE_REPORT_CUES,
    when no cue of that class stands near any place of the date: in its line, in the line before it or, in a layout with header
    rows, in the lines above it up to an empty line. Such a date is the date of a letter, a mail or an export (class DATE, which
    the annotator pass labels): the report is false. A date with the cue near it stays reported."""
    cues = DATE_REPORT_CUES.get(report["class"])
    date = FULL_DATE.search(report["text"])
    if not cues or not date or re.search(r"\d", report["text"][:date.start()] + report["text"][date.end():]):
        return False
    for match in re.finditer(re.escape(date.group()), text):
        line_start = text.rfind("\n", 0, match.start()) + 1
        above = text.rfind("\n\n", 0, line_start) + 1 if layout in HEADER_LAYOUTS else text.rfind("\n", 0, max(line_start - 1, 0)) + 1
        line_end = text.find("\n", match.end())
        if cues.search(text[above:len(text) if line_end < 0 else line_end]):
            return False
    return True


def reviewer_prompt(text: str, sheet: WideSheet, spans: Iterable[Span], urls: Iterable[Span]) -> str:
    """What a reviewer gets: the labelled strings, the URLs that label_urls() labelled, the look-alikes, the ordinary words that
    are also names, and the text. A text with typing errors on purpose (TYPO_VARIATION) starts with a note: a reviewer took the
    misspelled word "Cahet" (cachet) for a name (wide_pilot2-fr-000029)."""
    def listed(strings: Iterable[str]) -> str:
        return "\n".join(f"- {string}" for string in dict.fromkeys(strings)) or "(none)"

    urls = set(urls)
    typos = ("NOTE\nThe writer of this text made typing errors in ordinary words on purpose. A misspelled ordinary word is no name of a person.\n\n"
             if TYPO_VARIATION in sheet.writer_variations else "")
    return (f"{typos}LABELLED\n{listed(text[span.start:span.end] for span in spans if span not in urls)}\n\n"
            f"PUBLIC URLS\n{listed(text[span.start:span.end] for span in sorted(urls))}\n\n"
            f"NO LABEL ON PURPOSE\n{listed(value.text for value in sheet.values if not value.pieces and not is_name_word(value))}\n\n"
            f"ORDINARY WORDS\n{listed(value.text for value in sheet.values if is_name_word(value))}\n\n"
            f"TEXT\n{text}")


def review(client: anthropic.Anthropic, text: str, sheet: WideSheet, spans: list[Span], urls: list[Span], row: dict) -> None:
    """Ask each reviewer for values of the closed classes without a label, and for labelled names of persons that stand
    inside the name of a thing. Raise Rejected at the first confirmed report.

    A report of a string that the taxonomy never labels is not confirmed, and no more a report whose unlabelled part
    lies inside a look-alike of the sheet, inside the carrier of a sheet value or inside its cue ("ajs_anonymous_id="
    before a labelled id), or is the genitive "s" after a labelled name in a German document: these hold no value of their
    own. Two kinds of strings are covered for some classes only. An ordinary word of the sheet that is also a name
    (is_name_word) is not covered for a report of the class PERSON_NAME: the reviewer says that the text uses it as the name
    of a person. A URL of label_urls() (`urls`) is covered only for a report of the class URL: a report of another class
    says that it is the page of a person or holds a login, a secret or an address.
    The name of a thing is confirmed when it stands in the text with a PERSON_NAME span inside it; a name that the sheet
    itself put inside a thing does not count: the name piece of a split span (the owner in a device name), the name inside
    its carrier (the file name "Divya's AirPods backup.pdf" around the sheet text "Divya's AirPods"), and the name piece inside a
    part of a sheet value with several pieces that the text holds apart from the value (item 2 of the final step: the case name
    "Waldviertler Backwaren und Jurić" of a citation of the sheet; 6 of 6 such rejects of pilot 5b on case-law sheets were false). A
    street with the span of a surname inside is still confirmed, also when an address of the sheet holds the street: the address has
    no name piece there.
    Not confirmed either: a DATE_OF_BIRTH report of one to three digits (an age: AGE is a class of the annotator), and a
    URL or HOSTNAME report of a name that is reserved for examples and tests (RESERVED_HOST: localhost, example.invalid).
    Three kinds of false reports of pilot 2 (6 of 43 "unlabelled value" rejects, all by the Sonnet reviewer) are not confirmed:
    - a full date reported as DATE_OF_BIRTH, CARD_EXPIRY or PARTIAL_IDENTIFIER with no cue of that class near it (plain_date);
    - a PERSON_NAME report of an ordinary word of the sheet where it stands as that word: in lower case in running text
      (stands_as_word), or inside a longer word ("Tannentee" for the word "tanne");
    - a misspelled ordinary word in a text with typing errors on purpose: the reviewer is told (reviewer_prompt).
    A full date alone that is reported as PERSON_NAME is not confirmed either ('"ultimo_contacto": "23/5/2022"' by the Sonnet reviewer,
    wide_fix4_writer-pt-000010: 1 of 7 "unlabelled value" rejects of the live check of round 4).
    Tried and dropped: a sentence in REVIEWER_SYSTEM that a plain date is no date of birth and that the birth date of an animal is
    none. With it the Sonnet reviewer reported the hospital name "HÔPITAL JEAN MONNET" as the name of a person in 2 of 2 calls, without
    it in 0 of 2 (wide_fix3_writer-fr-000010; weak evidence, but code drops the date reports anyway).
    """
    layout = taxonomy.DOCUMENT[sheet.document_type].layout
    labelled = [value for value in sheet.values if value.pieces]
    lookalikes = [match.span() for value in sheet.values if not value.pieces and not is_name_word(value) for match in re.finditer(re.escape(value.text), text)]
    carriers = [place for value in labelled for place in copies(text, sheet, value)]
    cue_words = [value.cue for value in labelled if value.cue]
    cues = occurrences(text, cue_words) if cue_words else []
    genitives = [(span.end, span.end + 1) for span in spans if span.label == "PERSON_NAME" and GENITIVE_S.match(text, span.end)] if sheet.lang == GERMAN else []
    no_report = [Span(start, end, "") for start, end in lookalikes + carriers + cues + genitives]
    name_words = [Span(*match.span(), "") for value in sheet.values if is_name_word(value) for match in re.finditer(re.escape(value.text), text, re.IGNORECASE)]
    as_words = [word for word in name_words if stands_as_word(text, sheet, word.start, word.end)
                or LETTER.match(text[word.start - 1:word.start]) or LETTER.match(text, word.end)]
    by_rule = set(urls)
    of_sheet = [span for span in spans if span not in by_rule]
    in_a_thing = [place for value in labelled if len(value.pieces) > 1 or has_carrier(value) for place in copies(text, sheet, value)]
    names = [span for span in spans if span.label == "PERSON_NAME" and not any(start <= span.start and span.end <= end for start, end in in_a_thing)]

    def decision(report: dict) -> str:
        string = PORT_OR_PREFIX.sub("", report["text"].strip())
        if string in NEVER_LABELLED or never_labelled_url(string):
            return "never labelled"
        covered = (spans if report["class"] == "URL" else of_sheet) + no_report + (as_words if report["class"] == "PERSON_NAME" else name_words)
        judged = judge(report["text"], text, covered, folded=True)
        if judged == "unlisted" and report["class"] in HOST_CLASSES and RESERVED_HOST.fullmatch(string):
            return "never labelled"
        if judged == "unlisted" and report["class"] == "DATE_OF_BIRTH" and AGE_NUMBER.fullmatch(string):
            return "an age, no date"
        if judged == "unlisted" and plain_date(report, text, layout):
            return "a date without the cue of the class"
        if judged == "unlisted" and report["class"] == "PERSON_NAME" and FULL_DATE.fullmatch(string):
            return "a date, no name"
        return judged

    def sheet_names(thing: str) -> set[tuple[int, int]]:
        """Where a sheet value with several pieces has a name piece inside the thing, counted from the start of the thing."""
        return {(piece.start - at.start(), piece.end - at.start()) for value in labelled if len(value.pieces) > 1
                for at in re.finditer(re.escape(thing), value.text) for piece in value.pieces
                if piece.label_class == "PERSON_NAME" and at.start() <= piece.start and piece.end <= at.end()}

    def holds_a_name(thing: str) -> bool:
        places = [match.span() for match in re.finditer(re.escape(thing), text)] if thing else []
        by_the_sheet = sheet_names(thing)
        return any(start <= name.start and name.end <= end and (start, end) != (name.start, name.end)
                   and (name.start - start, name.end - start) not in by_the_sheet for start, end in places for name in names)

    for reviewer in REVIEWERS:
        answer, usage = call(client, reviewer, REVIEWER_SYSTEM, reviewer_prompt(text, sheet, spans, urls), REVIEW_SCHEMA, max_tokens=REVIEW_TOKENS)
        row["usage"].append({"step": "review", "model": reviewer, "calls": 1, **usage})
        reports = [{**report, "decision": decision(report)} for report in answer["unlabelled"]]
        things = [{"text": thing, "decision": "name inside a thing" if holds_a_name(thing) else "no labelled name inside"} for thing in answer["name_in_thing"]]
        row["reviews"].append({"reviewer": reviewer, "reports": reports, "name_in_thing": things})
        confirmed = [report for report in reports if report["decision"] == "unlisted"]
        if confirmed:
            raise Rejected(f"unlabelled value: {confirmed[0]['class']}")
        if any(thing["decision"] == "name inside a thing" for thing in things):
            raise Rejected("name of a person inside the name of a thing")


JOINED_BEFORE, JOINED_AFTER = re.compile(r"\d[./:,-]\d\Z"), re.compile(r"\d[./:,-]\d")  # a digit, one sign, the digit at the edge of a look-alike


def lookalike_places(text: str, sheet: WideSheet, placed: Iterable[tuple[int, int]]) -> list[tuple[int, int, SheetValue]]:
    """Where the look-alikes of the sheet stand in the text between boundaries: (start, end, the look-alike), in the order of the text.

    A place where a digit at the edge of the look-alike is joined to more digits by one of . / : , - is another string and no
    place of the look-alike: the emergency number "15" is not the day of "15/10/2025" (wide_pilot-fr-000158). A short look-alike of
    a block ("quantity; it stands in B1": 44) has its places only inside a text that code put (`placed`): the same short string in
    the lines of the writer is another thing (an age of 44). A long one (LONG_LOOKALIKE) that the writer repeats outside the block
    is the same thing there.
    """
    placed = list(placed)
    places = [(start, end, value) for value in sheet.values if not value.pieces for start, end in occurrences(text, [value.text])
              if not JOINED_BEFORE.search(text[:start + 1]) and not JOINED_AFTER.match(text, end - 1)
              and (value.block is None or len(value.text) >= LONG_LOOKALIKE or any(first <= start and end <= last for first, last in placed))]
    return sorted(places, key=lambda place: place[:2])


def check_lookalikes(text: str, sheet: WideSheet, annotated: Iterable[Span], placed: Iterable[tuple[int, int]]) -> None:
    """Raise Rejected if a span of the annotator overlaps a look-alike of the sheet where it stands (lookalike_places).

    A look-alike has no label by design (the weight of a parcel, a share of a batch). A span of the annotator on it says that
    the text reads as a fact about a person: the writer used the look-alike that way (3 of 4 such documents of the pilot), or
    the annotator is wrong. Both give a wrong label or a wrong gap, so the document goes. An ordinary word that is also a name
    is not checked here: the annotator gives no name spans.

    One overlap is right and stays: a span of the DATE family (DATE, TIMESTAMP) that starts before the look-alike. A clock time alone
    has no label, but a time stamp that holds a day is one TIMESTAMP span, so the look-alike "17:55" after a day ("Erstellt am:
    17.02.2025, 17:55 Uhr") is the end of that span (3 of the 6 overlaps of the pilot).
    """
    places = [(start, end) for start, end, value in lookalike_places(text, sheet, placed) if not is_name_word(value)]
    for span in annotated:
        if any(span.start < end and start < span.end and not (taxonomy.family(span.label) == "DATE" and span.start < start) for start, end in places):
            raise Rejected(f"annotated span on a look-alike: {span.label}")


def no_label(text: str, sheet: WideSheet, spans: Iterable[Span], placed: Iterable[tuple[int, int]], plain: Iterable[tuple[int, int, str]]) -> list[list]:
    """The entries of meta["no_label"] (decision D36), sorted: [start, end, kind] for each string of the text that has no label on purpose.

    - Each plain cell of a block (`plain`, as insert gives it; lead item C15), kind = PLAIN_KIND with the English header of its column.
      Raise Rejected for a span that overlaps one: the cell is no personal data by design, so the span is a wrong label (a short value
      of the sheet that is also the quantity of a row) or the cell reads as a fact about a person.
    - Each place of a look-alike of the sheet (lookalike_places), kind = the name of the look-alike without its notes for the writer
      (KIND_END; NAME_WORD_KIND for an ordinary word that is also a name). A place inside a span is no entry: the string is a part of a
      labelled value there (a longer value of the sheet, a time stamp that ends with the look-alike "17:55"). Raise Rejected for a
      span that holds only a part of a look-alike, or lies inside it: one of the two is wrong. No two entries overlap (wide_post
      refuses them): two look-alikes with the same text give one entry, a place that overlaps a plain cell gives none (the cell says
      what stands there), and a place that overlaps a longer look-alike gives none ("603" at the end of "482 915 603").
    """
    spans = list(spans)
    entries: dict[tuple[int, int], str] = {}
    for start, end, column in plain:
        over = next((span for span in spans if span.start < end and start < span.end), None)
        if over:
            raise Rejected(f"span on a plain cell: {over.label}")
        entries[start, end] = PLAIN_KIND.format(column)
    for start, end, value in sorted(lookalike_places(text, sheet, placed), key=lambda place: place[0] - place[1]):  # the longest first
        over = [span for span in spans if span.start < end and start < span.end]
        if over and not any(span.start <= start and end <= span.end for span in over):
            raise Rejected(f"span on a look-alike: {over[0].label}")
        if not over and not any(first < end and start < last for first, last in entries):
            entries[start, end] = NAME_WORD_KIND if is_name_word(value) else KIND_END.split(value.name)[0]
    return [[start, end, kind] for (start, end), kind in sorted(entries.items())]


def check_closed_patterns(text: str, sheet: WideSheet, spans: Iterable[Span], placed: Iterable[tuple[int, int]]) -> None:
    """Raise Rejected for a value of a closed class that a pattern of closed_patterns finds outside every span and outside the look-alikes
    of the sheet: an "Authorization: Basic" value, a client secret, a code of a coding system after its name, a booking reference
    (the table of closed_patterns.py). The sheet does not give it, so the writer invented it; the reviewers and the annotator pass
    miss some of these (lead decision B8 of gate G2: a code without a mark must reject a new document). A look-alike counts where it
    stands between boundaries (lookalike_places): the look-alike "44" does not hide a value that holds these two characters. A
    look-alike of a block counts only inside a text that code put (`placed`), also a long one: the page cursor of a block that the
    writer writes again after "Authorization: Basic" is a credential there, and the sheet does not give it."""
    placed = list(placed)
    lookalikes = [(first, last) for first, last, value in lookalike_places(text, sheet, placed)
                  if value.block is None or any(low <= first and last <= high for low, high in placed)]
    for start, end, name in closed_patterns.hits(text, list(spans)):
        if not any(first < end and start < last for first, last in lookalikes):
            raise Rejected(f"closed value without a label: {name}")


def check_date_patterns(text: str, spans: Iterable[Span]) -> None:
    """Raise Rejected (lead decision D25) if the date spans of a document that are a full date in digits show two patterns: no date style
    of DAY_MONTH_STYLES reads all of them ("29.03.2024" beside "10.1.2020", "15/06/2026" beside "12-07-2026"). A date in the ISO pattern
    and a time stamp of a machine syntax are no such span and count for nothing."""
    dates = list(dict.fromkeys(text[span.start:span.end] for span in spans if span.label in DATE_SPAN_CLASSES and NUMERIC_DAY.fullmatch(text, span.start, span.end)))
    if dates and not any(all(reads_in(date, style) for date in dates) for style in DAY_MONTH_STYLES):
        other = next(date for date in dates[1:] if not any(reads_in(dates[0], style) and reads_in(date, style) for style in DAY_MONTH_STYLES))
        raise Rejected(f"two patterns of a date in digits: {dates[0]} and {other}")


def check_doc(doc: Doc) -> None:
    """Raise ValueError if the spans of a finished document are not sound (an error of the code): every span lies in the text, after
    the span before it, and has an entity type of its class and a source (wide_types.py)."""
    spans, types, sources = doc.spans, doc.meta["span_types"], doc.meta["span_sources"]
    if spans != sorted(spans) or len(types) != len(spans):
        raise ValueError(f"{doc.id}: the spans are not sorted or span_types has another length")
    if len(sources) != len(spans) or not set(sources) <= set(SPAN_SOURCES):
        raise ValueError(f"{doc.id}: span_sources has another length than the spans or an entry that is not one of {SPAN_SOURCES}")
    for index, (span, entity_type) in enumerate(zip(spans, types)):
        if not 0 <= span.start < span.end <= len(doc.text) or span.label not in taxonomy.CLASS or index and span.start < spans[index - 1].end:
            raise ValueError(f"{doc.id}: the span {span} is outside the text, of an unknown class or overlaps the span before it")
        if entity_type not in taxonomy.ENTITY or taxonomy.ENTITY[entity_type].label_class != span.label:
            raise ValueError(f"{doc.id}: the span {span} has the entity type {entity_type!r}, which is no entity type of its class")


def generate(client: anthropic.Anthropic, sheet: WideSheet, name: str, seed: int) -> dict:
    """One sheet through every step. The row holds the accepted document, or the reject reason and what was made until then. It logs
    every answer of the annotator pass that could not be used, in call order (row["annotator_unusable"]: the step, the stop reason and
    the problems, as wide_annotate returns them; item 3 of the final step): also for a document that the second answer of a step saved.
    A refusal inside the annotator pass rejects the document with these entries too (wide_annotate.NotFinished); the "annotate" line of
    row["usage"] then holds the tokens of the steps that ended, and no token key when no step ended."""
    document = taxonomy.DOCUMENT[sheet.document_type]
    row = {"id": sheet.id, "writer": sheet.writer, "status": "accepted", "reason": None, "written": None, "text": None,
           "spans": [], "span_types": [], "urls_by_rule": [], "named_in_place": [], "usage": [], "reviews": [], "annotator_unusable": []}
    try:
        check_sheet_cues(sheet)
        max_tokens = min(max(WRITE_TOKENS_LEAST, WRITE_TOKENS_PER_WORD * sheet.words), WRITE_TOKENS_MOST)
        answer, usage = call(client, sheet.writer, WRITER_SYSTEM, writer_prompt(sheet), TEXT_SCHEMA, max_tokens=max_tokens)
        row["written"], row["usage"] = answer["text"], [{"step": "write", "model": sheet.writer, "calls": 1, **usage}]
        check_shape(row["written"], sheet)
        check_placeholders(row["written"], sheet)
        text, inserted, placed, plain = insert(row["written"], sheet)
        row["text"] = text
        check_file(text, sheet, after_post=False)
        check_marks(text, sheet, placed)
        check_blocks(text, sheet)
        types = label(text, sheet, inserted)
        row["spans"], row["span_types"] = [asdict(span) for span in types], list(types.values())
        check_labels(text, sheet, types, placed)
        check_fop_lines(text, sheet, types)
        row["named_in_place"] = named_in_place(text, sheet)
        check_double_labels(text, sheet)
        check_form_cues(text, sheet)
        if cut_address(text, types, inserted):
            raise Rejected("cut address")
        urls = label_urls(text, sheet, types)
        types = dict(sorted({**types, **urls}.items()))
        check_url_spans(text, types)
        check_addresses(text, sheet, types, placed)
        check_fillers(text, sheet, types, placed)
        row["spans"], row["span_types"], row["urls_by_rule"] = [asdict(span) for span in types], list(types.values()), [text[span.start:span.end] for span in urls]
        review(client, text, sheet, list(types), list(urls), row)
        check_closed_patterns(text, sheet, types, placed)
        try:
            annotated = wide_annotate.annotate(client, sheet, text, list(types))
        except wide_annotate.NotPlaced as problem:
            row["usage"].append({"step": "annotate", "model": wide_annotate.MODEL, **problem.usage})
            row["annotator_unusable"] = list(problem.unusable)
            raise
        row["usage"].append({"step": "annotate", "model": wide_annotate.MODEL, **annotated.usage})
        row["annotator_unusable"] = list(annotated.unusable)
        unlisted = [span.label for span in annotated.types if span.label in CLOSED_CLASSES]
        if unlisted:  # every value of a closed class is on the sheet (D33): the writer invented this one
            raise Rejected(f"unlisted value of a closed class: {unlisted[0]}")
        check_lookalikes(text, sheet, annotated.types, placed)
        for span in annotated.dropped:  # a sheet span that the pass replaces by a longer span of its own
            del types[span]
        types = dict(sorted({**types, **annotated.types}.items()))
        check_date_patterns(text, types)
        if cut_address(text, types, inserted):
            raise Rejected("cut address")
        shown = [variation for variation in shown_variations(sheet) if variation != wide_sheets.IN_PLACE_VARIATION or not row["named_in_place"]]
        doc = Doc(id=sheet.id, source=name, lang=sheet.lang, text=text, spans=list(types), meta={
            "label_space": LABEL_SPACE, "span_types": list(types.values()),
            "span_sources": [ANNOTATOR_SOURCE if span in annotated.types else SHEET_SOURCE for span in types],
            "annotated_classes": list(wide_annotate.ANNOTATED), "no_label": no_label(text, sheet, types, placed, plain),
            "country": sheet.country, "document_type": sheet.document_type, "domain": document.domain, "layout": document.layout,
            "writer": sheet.writer, "variations": sheet.sheet_variations + shown + sheet.post_variations,
        })
        doc = wide_post.apply(doc, sheet.post_variations, random.Random(f"{seed} {sheet.id}"))
        check_doc(doc)
        check_file(doc.text, sheet, after_post=True)
        row["text"], row["spans"], row["span_types"], row["meta"] = doc.text, [asdict(span) for span in doc.spans], doc.meta["span_types"], doc.meta
    except Rejected as problem:
        row["status"], row["reason"] = "rejected", str(problem)
    return row


def rejections(rows: list[dict], key: Callable[[dict], str]) -> dict[str, dict]:
    """Attempts, rejects and reject reasons of the rows, grouped by key(row)."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        groups[key(row)].append(row)
    return {group: {
        "attempts": len(members), "rejected": sum(row["status"] == "rejected" for row in members),
        "reasons": dict(Counter(row["reason"].split(":")[0] for row in members if row["status"] == "rejected")),
    } for group, members in sorted(groups.items())}


def build_manifest(name: str, seed: int, rows: list[dict], sheets: dict[str, WideSheet]) -> dict:
    accepted = [row for row in rows if row["status"] == "accepted"]
    in_place = [row for row in rows if in_place_values(sheets[row["id"]])]
    by_class: dict[str, Counter] = defaultdict(Counter)
    by_type: dict[str, Counter] = defaultdict(Counter)
    for row in accepted:
        lang = sheets[row["id"]].lang
        by_class[lang].update(span["label"] for span in row["spans"])
        by_type[lang].update(row["span_types"])
    tokens: dict[str, dict[str, Counter]] = defaultdict(lambda: defaultdict(Counter))
    for row in rows:
        for usage in row["usage"]:
            tokens[usage["step"]][usage["model"]].update({key: usage[key] for key in ("calls", *USAGE_KEYS) if key in usage})
    return {
        "name": name, "seed": seed, "label_space": LABEL_SPACE, "attempts": len(rows), "accepted": len(accepted),
        "rejected_by_reason": dict(Counter(row["reason"].split(":")[0] for row in rows if row["status"] == "rejected")),
        "rejections_by": {
            "language": rejections(rows, lambda row: sheets[row["id"]].lang),
            "layout": rejections(rows, lambda row: taxonomy.DOCUMENT[sheets[row["id"]].document_type].layout),
            "writer": rejections(rows, lambda row: row["writer"]),
        },
        "reviewer_reports": dict(Counter(report["decision"] for row in rows for entry in row["reviews"] for report in entry["reports"] + entry["name_in_thing"])),
        "spans_by_class": {lang: dict(sorted(counts.items())) for lang, counts in sorted(by_class.items())},
        "spans_by_entity_type": {lang: dict(sorted(counts.items())) for lang, counts in sorted(by_type.items())},
        # label_urls: URLs that the writer added. A row that was written before this step has none.
        "urls_labelled_by_rule": sum(len(row.get("urls_by_rule", ())) for row in accepted),
        "docs_without_masked_span": sum(1 for row in accepted if not any(taxonomy.masked_by_default(span["label"]) for span in row["spans"])),
        # the yield of the variation "a document number in the place of its name": a document with a naming word before the number does not show it
        "in_place_numbers": {"sheets": len(in_place), "accepted": sum(row["status"] == "accepted" for row in in_place),
                             "shown": sum(row["status"] == "accepted" and wide_sheets.IN_PLACE_VARIATION in row["meta"]["variations"] for row in in_place)},
        "tokens": {step: {model: dict(counts) for model, counts in sorted(models.items())} for step, models in sorted(tokens.items())},
        "prompt_sha256": {
            "writer_system": hashlib.sha256(WRITER_SYSTEM.encode()).hexdigest(),
            "writer_prompts": hashlib.sha256("\n\n".join(writer_prompt(sheets[row["id"]]) for row in rows).encode()).hexdigest(),
            "reviewer_system": hashlib.sha256(REVIEWER_SYSTEM.encode()).hexdigest(),
            "annotator_system": hashlib.sha256(wide_annotate.SYSTEM.encode()).hexdigest(),
        },
    }


def check_pools(plan_path: Path) -> None:
    """Raise ValueError unless the pool files of today are the pool files of the plan (plan.json of wide_sheets: "pools_sha"). The values
    and the field labels of a sheet come from the pools, and the checks of this module read the labels of today (pool_labels): a sheet
    of other pools would be judged by labels that it was not built with."""
    if not plan_path.exists():
        raise ValueError(f"no plan.json beside the sheets ({plan_path}): build the sheets with piily.synth.wide_sheets, which writes it")
    planned = json.loads(plan_path.read_text(encoding="utf-8")).get("pools_sha")
    if planned is None:
        raise ValueError(f"no pools_sha in {plan_path}: build the sheets again with the sheet builder of round 5")
    today = wide_sheets.pools_sha()
    changed = sorted(path for path in planned.keys() & today.keys() if planned[path] != today[path])
    new, gone = sorted(today.keys() - planned.keys()), sorted(planned.keys() - today.keys())
    if changed or new or gone:
        listed = "; ".join(f"{name}: {', '.join(paths) or '-'}" for name, paths in (("changed", changed), ("new", new), ("gone", gone)))
        raise ValueError(f"the pools of today are not the pools of {plan_path} ({listed}): build the sheets again")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", required=True, help="the folder data/synth/<name> that holds sheets.jsonl and plan.json")
    parser.add_argument("--workers", type=int, required=True)
    parser.add_argument("--limit", type=int, help="write only the first N sheets")
    parser.add_argument("--seed", type=int, default=0, help="seed of the post-processing step")
    args = parser.parse_args()

    out = ROOT / "data" / "synth" / args.name
    check_pools(out / "plan.json")
    sheets = list(read_sheets(out / "sheets.jsonl"))[:args.limit]
    for sheet in sheets:
        check_sheet(sheet)
    generated_path = out / "generated.jsonl"
    done = {json.loads(line)["id"] for line in generated_path.open(encoding="utf-8")} if generated_path.exists() else set()
    todo = [sheet for sheet in sheets if sheet.id not in done]
    print(f"{len(sheets)} sheets, {len(done)} already generated, {len(todo)} to do", flush=True)

    client = anthropic.Anthropic(max_retries=6)
    with generated_path.open("a", encoding="utf-8") as log, ThreadPoolExecutor(args.workers) as pool:
        for count, row in enumerate(pool.map(lambda sheet: generate(client, sheet, args.name, args.seed), todo), 1):
            log.write(json.dumps(row, ensure_ascii=False) + "\n")
            log.flush()
            if count % 50 == 0:
                print(f"{count}/{len(todo)}", flush=True)

    by_id = {sheet.id: sheet for sheet in sheets}
    rows = [row for row in map(json.loads, generated_path.open(encoding="utf-8")) if row["id"] in by_id]
    with (out / "docs.jsonl").open("w", encoding="utf-8") as docs:
        for row in rows:
            if row["status"] == "accepted":
                sheet = by_id[row["id"]]
                docs.write(json.dumps({"id": row["id"], "source": args.name, "lang": sheet.lang, "text": row["text"], "spans": row["spans"], "meta": row["meta"]},
                                      ensure_ascii=False) + "\n")
    manifest = build_manifest(args.name, args.seed, rows, by_id)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
