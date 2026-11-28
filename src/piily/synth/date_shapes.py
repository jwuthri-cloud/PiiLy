"""The shapes of dates and clock times as regexes: what the annotator proposes as a date candidate (DATE) and what code labels as a
date by its shape (CODE_DATE, EDIFACT_DATE, BANK_DATE, DAY_WITHOUT_YEAR). The module text of wide_annotate.py says what each shape is for
("Dates that code labels", "The clock time of a time stamp").

The module imports only `re`, so wide_kinds and wide_kind_model can test the shape of a span without the annotator and its prompt.
The regexes were moved here from wide_annotate.py in round 5 without a change. The fix round of wave 1 then added four month names
to MONTH: "septiembre" and "octubre" (the generator writes them: train_sheets.MONTHS) and the Austrian "Jänner" and "Feber".
Wave 2 of round 5 added BANK_DATE and took the dot after a full month name out of MONTH; its fix round lets one space or tab stand
after the colon of a SWIFT tag (SWIFT_TAG_GAP). The fix round of wave 3 added the two date forms of a passenger list message to
EDIFACT_DATE. wide_kinds reads this module and its file
is frozen: after every change here, results/logs/v2_build/annotator-rules/date_kinds.py must show that wide_kinds.date_kind gives
every DATE and TIMESTAMP span of data/synth/train_wide_r2r3_v2s2 the type that it gave before, and wide_kinds.code_kind every
other span that the annotator pass gave.
"""

import re

# Month names and their short forms in en, fr, es, de, it, pt (every name of train_sheets.MONTHS; "setiembre", "Jänner" and "Feber" too).
# A dot belongs to the month only after a short form ("12 avr. 2024", "3. Sept."): after a full name it is the period of the sentence
# ("el 30 de noviembre."). Until wave 2 of round 5 every name could take the dot.
MONTH = (
    r"(?:jan(?:uary|vier|uar|eiro|\.)?|jän(?:ner|\.)?|ene(?:ro|\.)?|gen(?:naio|\.)?|feb(?:ruary|ruar|rero|braio|er|\.)?|f[ée]v(?:rier|ereiro|\.)?|mar(?:ch|s|zo|ço|\.)?|märz"
    r"|mär\.?|apr(?:il|ile|\.)?|avr(?:il|\.)?|abr(?:il|\.)?|may|mai|mayo|mag(?:gio|\.)?|maio|jun(?:e|i|io|ho|\.)?|juin|giu(?:gno|\.)?|jul(?:y|i|io|ho|\.)?"
    r"|juil(?:let|\.)?|lug(?:lio|\.)?|aug(?:ust|\.)?|ao[uû]t|ago(?:sto|\.)?|sep(?:t(?:ember|embre|iembre|\.)?|\.)?|set(?:tembre|iembre|embro|\.)?"
    r"|oct(?:ober|obre|ubre|\.)?|okt(?:ober|\.)?|ott(?:obre|\.)?|out(?:ubro|\.)?|nov(?:ember|embre|iembre|embro|\.)?|dec(?:ember|\.)?|d[ée]c(?:embre|\.)?"
    r"|dez(?:ember|embro|\.)?|dic(?:iembre|embre|\.)?)"
)
CLOCK = r"\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d+)?(?: ?(?:Z|[+-]\d{2}:?\d{2}))?"
DAY = r"\d{1,2}(?:er|\.|º|°|st|nd|rd|th)?"
DATE = re.compile(
    r"(?<![\w./-])(?:"
    rf"\d{{4}}-\d{{2}}-\d{{2}}(?:[T ]{CLOCK})?"  # 2026-11-24, 2026-11-24T09:14:07+01:00
    r"|\d{2}/[A-Za-z]{3}/\d{4}(?::\d{2}:\d{2}:\d{2}(?: [+-]\d{4})?)?"  # 24/Nov/2026:09:14:07 +0100
    r"|(?:19|20)\d{6}T\d{6}Z?"  # 20261124T091407Z (iCalendar, basic ISO 8601)
    rf"|\d{{1,2}}[./-]\d{{1,2}}[./-](?:\d{{4}}|\d{{2}})(?:,? {CLOCK})?"  # 24/11/2026, 24.11.26 09:14
    rf"|{DAY} (?:de |of )?{MONTH}(?:,? (?:de )?\d{{4}})?"  # 24 novembre 2026, 3. März, 8 de junio de 2020
    rf"|{MONTH} \d{{1,2}}(?:st|nd|rd|th)?(?:,? \d{{4}}| \d{{2}}:\d{{2}}:\d{{2}})?"  # November 24, 2026; Nov 24 09:14:07
    rf"|{MONTH} (?:de )?\d{{4}}"  # mars 2024, junio de 2020
    r"|(?:0?[1-9]|1[0-2])/(?:19|20)\d{2}"  # 02/2023
    r")(?![\w/-])",
    re.IGNORECASE,
)

# ---- Dates that code labels by their shape ----
DAY_OF_MONTH, MONTH_NUMBER = r"(?:0?[1-9]|[12]\d|3[01])", r"(?:0?[1-9]|1[0-2])"  # with or without a leading zero
DD, MM, YEAR = r"(?:0[1-9]|[12]\d|3[01])", r"(?:0[1-9]|1[0-2])", r"(?:19|20)\d{2}"
HH, SIXTY, HOUR = r"(?:[01]\d|2[0-3])", r"[0-5]\d", r"(?:[01]?\d|2[0-3])"
ZONE = r"(?: ?(?:Z|[+-](?:0\d|1[0-4]):?[0-5]\d)| (?:GMT|UTC))"  # Z; +01:00; -0400; GMT (mail header); "-16:00" is the end of a time range
MERIDIEM = r"[ \u00a0\u202f]?(?:[AaPp][Mm]|[AaPp]\. ?[Mm]\.)(?!\w)"  # 8:58 PM; 9:40 am; 7:02 a. m.
HOUR_UNIT = r" ?(?:h|Uhr)(?!\w)"  # 17:53 h; 13.56 Uhr
# The clock time of a time stamp: 09:14, 09:14:07, 09:14:07,113 with its zone, its AM or PM or its unit; with a dot or an "h" between the
# hours and the minutes only where the unit shows that it is a time (21.28 h, 13.56 Uhr, 08h42).
TIME = (
    rf"(?:{HOUR}:{SIXTY}(?::{SIXTY}(?:[.,]\d{{1,9}})?)?(?:{ZONE}|{MERIDIEM}|{HOUR_UNIT})?"
    rf"|{HOUR}\.{SIXTY}{HOUR_UNIT}|{HOUR} ?h ?{SIXTY}(?!\w))"
)
GERMAN_AM = re.compile(r"[ \u00a0\u202f]?am$")  # in a German text "am" after a time is the preposition of the next words (14:30 am Bahnhof)
ENGLISH_MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"  # the stamps of web servers and of syslog use these short forms


def numeric_day(year: str) -> str:
    """Regex of a day, a month and a year in digits with one separator, day first or month first (24.11.2026, 02/22/2022)."""
    return "(?:" + "|".join(rf"(?:{DAY_OF_MONTH}{mark}{MONTH_NUMBER}|{MONTH_NUMBER}{mark}{DAY_OF_MONTH}){mark}{year}" for mark in (r"\.", "/", "-")) + ")"


# A day, a month in words and a year of four digits, day first or month first: 3 Mar 2026; 12 de noviembre de 2025; 19. April 2022; April 12, 2023.
WORD_DAY = (
    rf"(?:{DAY_OF_MONTH}(?:\.|er|º|°)? (?:de |of )?(?i:{MONTH}) (?:de )?{YEAR}"
    rf"|(?i:{MONTH}) {DAY_OF_MONTH}(?:st|nd|rd|th)?,? {YEAR})"
)
CODE_DATE = re.compile(
    r"(?<![\w./-])(?:"
    rf"{YEAR}-{MM}-{DD}[T ]{TIME}"  # 2026-11-24T09:14:07+01:00; 2026-11-24 09:14:07,113
    rf"|{DD}/{ENGLISH_MONTH}/{YEAR}:{HH}:{SIXTY}:{SIXTY}(?: [+-]\d{{4}})?"  # 24/Nov/2026:09:14:07 +0100
    rf"|{YEAR}{MM}{DD}T{HH}{SIXTY}{SIXTY}Z?"  # 20261124T091407Z (iCalendar, basic ISO 8601)
    rf"|{YEAR}{MM}{DD}{HH}{SIXTY}(?:{SIXTY}(?:\.\d{{1,4}})?)?(?:[+-]\d{{4}})?"  # 20220227101500 (HL7: 12 or 14 digits)
    rf"|{numeric_day(rf'(?:{YEAR}|[0-9]{{2}})')},? {TIME}"  # 24/11/2026, 09:14; 24.11.26 09:14:07; 9/23/26, 8:58 PM; 15/01/2023, 21.28 h
    rf"|{WORD_DAY},? {TIME}"  # 3 Mar 2026 09:14:02 +0100 (mail header); 12 de noviembre de 2025, 17:53 h
    rf"|{ENGLISH_MONTH} {{1,2}}\d{{1,2}} {HH}:{SIXTY}:{SIXTY}(?! \d{{4}}\b)"  # Nov 24 09:14:07 (syslog)
    rf"|{MM}-{DD} {HH}:{SIXTY}:{SIXTY}(?:\.\d{{3,6}})?"  # 11-29 09:14:02.113 (Android log)
    rf"|{YEAR}-{MM}-{DD}"  # 2026-11-24
    rf"|{numeric_day(YEAR)}"  # 24/11/2026; 3.4.2024
    r")(?![\w/-]|[.:]\w)"
)
FULL_DAY = re.compile(rf"{YEAR}-{MM}-{DD}|{numeric_day(YEAR)}")  # the two shapes of CODE_DATE without a clock time
YYMMDD = rf"\d{{2}}{MM}{DD}"
# The dates of an EDIFACT message, which stand between the signs of its syntax: the value of a DTM segment whose format code says that it
# holds a full day (102: CCYYMMDD; 203 and 204: with the clock time), and the stamp of the UNB header (YYMMDD:HHMM). The group is the date.
# A passenger list message (PAXLST) writes its dates in two more forms (the guide of WCO, IATA and ICAO; makers/contact.py names the source
# next to its PAXLST formats): six digits YYMMDD and no format code (DTM+36:150723' the expiry and DTM+182:121006' the issue of the travel
# document), and the departure with its clock time and the format code 201 (DTM+189:1303221615:201'). The six digits after the qualifier 329
# are the birth date of the passenger, a date of birth: no date by its shape (PAXLST_BIRTH).
PAXLST_BIRTH = "329"
EDIFACT_DATE = re.compile(
    rf"\bDTM\+\d{{1,3}}:({YEAR}{MM}{DD}):102(?=['+:])"
    rf"|\bDTM\+\d{{1,3}}:({YEAR}{MM}{DD}{HH}{SIXTY}(?:{SIXTY})?):20[34](?=['+:])"
    rf"|\bUNB\+[^'\n]*?\+(\d{{2}}{MM}{DD}:{HH}{SIXTY})\+"
    rf"|\bDTM\+(?!{PAXLST_BIRTH}:)\d{{1,3}}:({YYMMDD})(?=')"
    rf"|\bDTM\+\d{{1,3}}:({YYMMDD}{HH}{SIXTY}):201(?=['+:])"
)
# The YYMMDD dates of a bank message, which stand glued to the signs of its syntax (decision D40 B3). SWIFT MT940 and MT103: the date of a
# balance after its debit or credit mark (:60F:, :60M:, :62F:, :62M:, :64:, :65:), the value date at the start of a statement line (:61:; the
# entry date MMDD that may follow it has no year and stays outside) and the value date of a transfer (:32A:). BAI2: the creation date of the
# file header (record 01), the as-of date of the group header (02) and the value date of a detail record with the funds type V (16). The
# group is the date. The field formats are written from memory; no public source was read for them (decision D43).
# A writer may put one space or tab after the colon of a SWIFT tag (SWIFT_TAG_GAP): 1 of the 14 ":32A:" lines of train_wide_r2r3_v2s2 has it
# (wide_r2_6k-fr-000180, ":32A: 260317CHF1250,00"). The other 13 are read without it; no other document type of that set has a match.
SWIFT_TAG_GAP = r"[ \t]?"
BALANCE_TAG = rf"^[ \t]*:(?:6[02][FM]|6[45]):{SWIFT_TAG_GAP}[CD]"  # the tag of a balance with its debit or credit mark: ":60F:C", ":64: D"
VALUE_TAG = rf"^[ \t]*:32A:{SWIFT_TAG_GAP}"  # the tag of the value date, the currency and the amount of a transfer
STATEMENT_TAG = rf"^[ \t]*:61:{SWIFT_TAG_GAP}"  # the tag of a statement line; its value date follows
ENTRY_MARK = rf"(?:{MM}{DD})?R?[CD]"  # after the value date of a statement line: the entry date MMDD and the debit or credit mark (C, D, RC, RD)
BANK_DATE = re.compile(
    rf"{BALANCE_TAG}({YYMMDD})(?=[A-Z]{{3}}\d)"  # :60F:C260317EUR1234,56
    rf"|{STATEMENT_TAG}({YYMMDD})(?={ENTRY_MARK})"  # :61:2603180318D250,00NTRFNONREF
    rf"|{VALUE_TAG}({YYMMDD})(?=[A-Z]{{3}}\d)"  # :32A:260317EUR1234,56
    rf"|^01,[^,\n]*,[^,\n]*,({YYMMDD}),{HH}{SIXTY},"  # 01,0004,12345,260317,1249,1,,,2/
    rf"|^02,[^,\n]*,[^,\n]*,[^,\n]*,({YYMMDD}),"  # 02,12345,0004,1,260316,2359,USD,2/
    rf"|^16,\d{{3}},\d*,V,({YYMMDD}),",  # 16,165,1500000,V,260318,,REF/
    re.MULTILINE,
)
DAY_WITHOUT_YEAR = rf"(?:{DD}/{MM}|{DD}\.{MM}\.)"  # 12/03; 03.04.
