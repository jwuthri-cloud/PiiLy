"""Rules-only baseline: regular expressions with checksums. No model, no download.

Source: written for this project with the Python standard library only (re, ipaddress).
Licence: the project's own. No external file is used. The tables below (IBAN lengths, card
issuer prefixes, phone digit counts) were written from the public standards as the author
knows them, not read from a file: ISO 13616 / SWIFT IBAN registry, ISO/IEC 7812 issuer
prefixes, ITU E.164 and the national numbering plans. tests/test_regex_rules.py checks every
IBAN country against its registry example and every card network against a public test number.

What it finds. Precision comes first: a form that a date, an amount, a version number, an
order number or a timestamp can also take is left out.
    EMAIL       local@domain with a dotted domain and a letters-only top-level domain.
    FINANCIAL   IBAN: upper case, compact or with single spaces, country code and length
                from _IBAN_LENGTHS, mod-97 check.
                Payment card: 13-19 digits, compact or grouped 4-4-4-4, 4-6-5, 4-6-4 with
                spaces or hyphens, issuer prefix and length from _CARD_RANGES, Luhn check.
    IP_ADDRESS  IPv4 with four valid octets; IPv6 with at least three groups (checked by
                ipaddress.IPv6Address); MAC address as six hex pairs.
    PHONE       international: "+" and 8-15 digits, or "00" and a calling code from
                _NATIONAL_DIGITS, with the digit count of that country where it is listed.
                National, only with separators: trunk-zero numbers of 9-12 digits (DE, FR,
                GB, IT landline, BR with 0), French pairs with dots, North America
                (415) 555-0134 / 415-555-0134 / 415.555.0134, Spain and Portugal
                612 345 678 / 612 34 56 78 / 91 234 56 78 / 21 234 5678, Italian mobile
                333 1234567, Brazil (11) 91234-5678.

Known limits (by design, recall is given up for precision):
- No names, addresses, identifiers, dates of birth, user names or secrets. FINANCIAL is
  only IBAN and card numbers: no BIC, plain account number, CVV or crypto wallet.
- A card number or IBAN with a wrong checksum is not matched. Synthetic test sets often
  hold random card digits that fail the Luhn check; they are missed.
- A card number passes for about 1 in 10 random digit runs that have a card prefix and
  length, so a 16-digit order number that starts like a card can match. A grouped card
  number right after a digit group, or followed by another group of four digits, is taken
  as a longer number and not matched. Grouped 19-digit cards are not matched.
- IBAN in lower case, or with separators other than single spaces, is not matched.
- Phone numbers written as one digit run without "+" are not matched. A national number
  next to another digit group ("12 030 1234567") is not matched. North American numbers
  with spaces only or with an exchange that starts with 0 or 1 (unless the area code is in
  brackets or a 1 leads), Portuguese landlines written 212 345 678, Brazilian numbers
  without brackets, and the national forms of other countries are not matched.
  An extension is part of the span only as "x123" or "ext 123".
  Also not matched: a number right after "=" or "/" ("tel=+14155550134"), a number before
  ",digit" (a CSV field), "+49 (0)30 / 1234567" (spaces around "/"), "+33 06 12 34 56 78"
  (trunk zero kept after the calling code).
- Not read as a phone number, to keep dates and decimals out: a trunk-zero number that starts
  like a date with a four-digit year ("05-12-2024 14", "05/2024 150"), and "+" before one dot
  and at most seven digits ("+48.856613", a coordinate). The price: "02-2012-3456" is missed.
- A number that has the exact form of a phone number is matched even when it is something
  else: a US social security number written with spaces and a leading 0, a nine-digit
  amount "745 173 774" with no currency next to it, an order number "0123-456789", a US
  ZIP+4 code "02420-6664", a two-digit-year date before a number "01-02-24 1500", a signed
  number "+25000000" or "+616.588.661".
- Four-part version or section numbers with a part of two or more digits ("10.0.0.1") are
  matched as IPv4. Four one-digit parts ("1.2.3.4", also the public resolvers 8.8.8.8 and
  1.1.1.1) are not matched, nor is a number right after the word "version".
- IPv6 in short forms with fewer than three groups ("::1", "fe80::1") or with "::" at
  either end is not matched. MAC addresses with dots (001a.2b3c.4d5e) are not matched; the
  hyphen form needs one hex letter. IPv6 and MAC right after a colon ("MAC:00:1A:...") are
  not matched.
- E-mail local parts longer than 64 characters and addresses with spaces around "@" are
  not matched; "git@github.com" in a repository address is matched. The span starts on a
  letter or digit: "o'neill@example.com" gives "neill@example.com", and a "_" around the
  address (markup) is left out. With no space after a sentence end, the next word is read
  as part of the domain ("bob@example.com.Thanks").
- load(threads) takes the argument of the detector interface; the rules run on one thread.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Callable
from dataclasses import dataclass

from ..types import Span

NAME = "regex_rules"


@dataclass(frozen=True)
class _Rule:
    label: str
    pattern: re.Pattern[str]
    accept: Callable[[re.Match[str]], bool] | None = None  # a check the pattern cannot express


def _digits(value: str) -> str:
    return "".join(ch for ch in value if ch in "0123456789")


# --- e-mail ----------------------------------------------------------------------------
# A match starts on a letter or digit, and the two lookbehinds allow that only at the start
# of a run of local-part characters, so a long run without "@" is not read once per character.
# The address may be followed by "_" (markup such as _a@b.org_), not by "-", a letter or a digit.
_EMAIL = re.compile(
    r"(?<![^\W_])(?<![^\W_][._%+\-])[^\W_][\w.%+\-]{0,63}"
    r"@(?![0-9]x\.)"                                   # not an image file name: logo@2x.png
    r"(?:[^\W_][\w\-]{0,62}\.){1,8}[^\W\d_]{2,24}(?!-|_*[^\W_])"
)

# --- IBAN ------------------------------------------------------------------------------
_IBAN_LENGTHS = {
    "AD": 24, "AE": 23, "AL": 28, "AT": 20, "AZ": 28, "BA": 20, "BE": 16, "BG": 22, "BH": 22,
    "BR": 29, "BY": 28, "CH": 21, "CR": 22, "CY": 28, "CZ": 24, "DE": 22, "DK": 18, "DO": 28,
    "EE": 20, "EG": 29, "ES": 24, "FI": 18, "FO": 18, "FR": 27, "GB": 22, "GE": 22, "GI": 23,
    "GL": 18, "GR": 27, "GT": 28, "HR": 21, "HU": 28, "IE": 22, "IL": 23, "IS": 26, "IT": 27,
    "JO": 30, "KW": 30, "KZ": 20, "LB": 28, "LI": 21, "LT": 20, "LU": 20, "LV": 21, "MC": 27,
    "MD": 24, "ME": 22, "MK": 19, "MR": 27, "MT": 31, "MU": 30, "NL": 18, "NO": 15, "PK": 24,
    "PL": 28, "PS": 29, "PT": 25, "QA": 29, "RO": 24, "RS": 22, "SA": 24, "SE": 24, "SI": 19,
    "SK": 24, "SM": 27, "TN": 24, "TR": 26, "UA": 29, "VA": 22, "VG": 24, "XK": 20,
}


def _iban_pattern() -> re.Pattern[str]:
    """One alternative per IBAN length, so the pattern reads exactly that many characters."""
    alternatives = []
    for length in sorted(set(_IBAN_LENGTHS.values())):
        countries = "|".join(code for code, size in _IBAN_LENGTHS.items() if size == length)
        alternatives.append(rf"(?:{countries})[0-9]{{2}}(?:[ \u00a0\u202f]?[A-Z0-9]){{{length - 4}}}")
    return re.compile(rf"(?=[A-Z]{{2}}[0-9]{{2}})(?<![A-Za-z0-9])(?:{'|'.join(alternatives)})(?![A-Za-z0-9])")


def _iban_checksum_ok(match: re.Match[str]) -> bool:
    compact = re.sub(r"[^A-Z0-9]", "", match.group())
    return int("".join(str(int(ch, 36)) for ch in compact[4:] + compact[:4])) % 97 == 1


# --- payment card ----------------------------------------------------------------------
# (first prefix, last prefix, lengths): the number must start inside the prefix range.
_CARD_RANGES: tuple[tuple[str, str, frozenset[int]], ...] = (
    ("4", "4", frozenset({13, 16, 19})),              # Visa
    ("51", "55", frozenset({16})),                    # Mastercard
    ("2221", "2720", frozenset({16})),                # Mastercard 2-series
    ("34", "34", frozenset({15})),                    # American Express
    ("37", "37", frozenset({15})),
    ("300", "305", frozenset(range(14, 20))),         # Diners Club
    ("36", "36", frozenset(range(14, 20))),
    ("38", "39", frozenset(range(14, 20))),
    ("3528", "3589", frozenset(range(16, 20))),       # JCB
    ("50", "50", frozenset(range(13, 20))),           # Maestro
    ("56", "69", frozenset(range(13, 20))),           # Maestro, Discover, UnionPay
)

_CARD = re.compile(
    r"(?=[0-9])(?<![\w+/=])(?<![0-9][.\-])"           # not inside a word, a phone number or a decimal
    r"(?:[0-9]{13,19}"
    r"|(?<![0-9] )(?:[0-9]{4}(?P<a>[ \-])[0-9]{4}(?P=a)[0-9]{4}(?P=a)[0-9]{4}"
    r"|[0-9]{4}(?P<b>[ \-])[0-9]{6}(?P=b)[0-9]{4,5})(?! [0-9]{4})"  # not part of a longer grouped number
    r")(?!\w)(?![.\-/][0-9])",
    re.ASCII,
)


def _luhn_ok(digits: str) -> bool:
    total = 0
    for position, char in enumerate(reversed(digits)):
        value = int(char)
        if position % 2:
            value = value * 2 - 9 * (value > 4)
        total += value
    return total % 10 == 0


def _card_ok(match: re.Match[str]) -> bool:
    digits = _digits(match.group())
    known_issuer = any(
        low <= digits[:len(low)] <= high and len(digits) in lengths for low, high, lengths in _CARD_RANGES
    )
    return known_issuer and _luhn_ok(digits)


# --- IP and MAC addresses --------------------------------------------------------------
_OCTET = r"(?:25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])"
_IPV4 = re.compile(
    r"(?=[0-9])(?<![\w.\-])"
    r"(?<!ersion )(?<!ersión )(?<!ersione )(?<!ersão )"  # version, Version, versión, versione, versão
    rf"{_OCTET}(?:\.{_OCTET}){{3}}(?!\w)(?!\.[0-9])",
    re.ASCII,
)
_HEXTET = r"[0-9A-Fa-f]{1,4}"
_IPV6 = re.compile(rf"(?<![\w:]){_HEXTET}(?:::?{_HEXTET}){{2,7}}(?!\w)(?!::?[0-9A-Fa-f])", re.ASCII)
_HEX_PAIR = r"[0-9A-Fa-f]{2}"
_MAC = re.compile(
    rf"(?={_HEX_PAIR}[:\-])(?<![\w:\-])(?:{_HEX_PAIR}(?::{_HEX_PAIR}){{5}}(?!:[0-9A-Fa-f])"
    rf"|(?=[0-9\-]{{0,15}}[A-Fa-f]){_HEX_PAIR}(?:-{_HEX_PAIR}){{5}}(?!-[0-9A-Fa-f]))(?!\w)",
    re.ASCII,
)


def _ipv4_ok(match: re.Match[str]) -> bool:
    """Four one-digit parts are a section or version number far more often than an address."""
    return any(len(octet) > 1 for octet in match.group().split("."))


def _ipv6_ok(match: re.Match[str]) -> bool:
    try:
        ipaddress.IPv6Address(match.group())
    except ipaddress.AddressValueError:
        return False
    return True


# --- phone numbers ---------------------------------------------------------------------
# Calling code -> (fewest, most) digits of the national number without its trunk zero.
_NATIONAL_DIGITS = {
    "1": (10, 10),    # United States, Canada
    "32": (8, 9),     # Belgium
    "33": (9, 9),     # France
    "34": (9, 9),     # Spain
    "39": (6, 11),    # Italy
    "41": (9, 9),     # Switzerland
    "43": (6, 13),    # Austria
    "44": (9, 10),    # United Kingdom
    "49": (6, 13),    # Germany
    "52": (10, 11),   # Mexico
    "55": (10, 11),   # Brazil
    "351": (9, 9),    # Portugal
    "352": (6, 11),   # Luxembourg
    "353": (7, 9),    # Ireland
}
_CURRENCY_CODES = ("EUR", "USD", "GBP", "CHF", "BRL")
_SPACE = r"[ \u00a0\u202f]"        # space, no-break space, narrow no-break space
_GAP = r"[ \u00a0\u202f.\-]"       # one separator between digit groups
_EXTENSION = rf"(?:{_SPACE}?(?:x|[Ee]xt\.?{_SPACE}?)[0-9]{{1,5}})?"   # 415-555-0134x123, ... ext 123

_PHONE_BEFORE = (
    r"(?<![\w+#/=])(?<!\w-)"                          # not inside a word, URL, key=value or code
    r"(?<![0-9][ \u00a0\u202f.:])"                    # not a later group of a number, date or time
    rf"(?<![€$£¥])(?<![€$£¥]{_SPACE})"                # not an amount
    + "".join(rf"(?<!{code}{_SPACE})" for code in _CURRENCY_CODES)
)
_PHONE_AFTER = (
    r"(?!\w)(?![ \u00a0\u202f.,:/\-]?[0-9])"          # no further digit group
    rf"(?!{_SPACE}?(?:[€$£¥%]|(?:{'|'.join(_CURRENCY_CODES)}|[Ee]uros?)\b))"
)

_PLUS = (
    r"\+(?P<number>[1-9][0-9]{0,13}"
    rf"(?:{_GAP}?\([0-9]{{1,4}}\){_GAP}?[0-9]{{1,14}})?"            # +49 (0) 30, +1 (415) 555
    r"(?:[ \u00a0\u202f.\-/][0-9]{1,14}){0,7})" + _EXTENSION
)
_ZERO_ZERO = (
    rf"00(?P<number>(?:{'|'.join(_NATIONAL_DIGITS)}){_GAP}[0-9]{{1,14}}"
    r"(?:[ \u00a0\u202f.\-/][0-9]{1,14}){0,6})" + _EXTENSION
)
_TRUNK_ZERO = (
    r"(?![0-9]{3}-[0-9]{2}-[0-9]{4}(?![0-9]))"                       # US social security number form
    rf"(?![0-9]{{2}}(?:{_GAP}[0-9]{{2}}{_GAP}|[/\-])(?:19|20)[0-9]{{2}}(?![0-9]))"  # date: 05-12-2024, 05/2024
    rf"(?:\(0[1-9][0-9]{{1,4}}\){_SPACE}?"                           # (030) 1234567
    rf"|0[1-9][0-9]{{0,4}}(?:{_SPACE}?/{_SPACE}?|[ \u00a0\u202f\-]))"  # 030/1234567, 030 1234567
    r"[0-9]{2,8}(?:[ \u00a0\u202f\-][0-9]{2,8}){0,3}"                # five groups at most: 01 23 45 67 89
)
_FRENCH_DOTS = r"0[1-9](?:\.[0-9]{2}){4}"                            # 01.23.45.67.89
_NORTH_AMERICA = (
    r"(?:(?:1[ .\-])?\([2-9][0-9]{2}\) ?[0-9]{3}[ .\-]"              # (415) 555-0134
    r"|1[ .\-][2-9][0-9]{2}(?P<a>[.\-])[0-9]{3}(?P=a)"               # 1-800-555-0199
    r"|[2-9][0-9]{2}(?P<b>[.\-])[2-9][0-9]{2}(?P=b))"                # 415-555-0134, 415.555.0134
    r"[0-9]{4}" + _EXTENSION
)
_IBERIAN = (
    r"(?:[6-9][0-9]{2}(?P<a>[ \-])[0-9]{3}(?P=a)(?!000)[0-9]{3}"     # 612 345 678, not a round amount
    r"|[6-9][0-9]{2}(?P<b>[ \-])[0-9]{2}(?P=b)[0-9]{2}(?P=b)[0-9]{2}"  # 612 34 56 78
    r"|[289][0-9](?P<c>[ \-])[0-9]{3}(?P=c)[0-9]{2}(?P=c)[0-9]{2}"   # 91 234 56 78
    r"|2[12] [0-9]{3} [0-9]{4})"                                     # 21 234 5678
)
_ITALIAN_MOBILE = (
    r"3[1-9][0-9](?:[ \-][0-9]{6,7}"                                 # 333 1234567
    r"|(?P<a>[ \-])[0-9]{3}(?P=a)[0-9]{4}"                           # 333 123 4567
    r"|(?P<b>[ \-])[0-9]{2}(?P=b)[0-9]{2}(?P=b)[0-9]{3})"            # 333 12 34 567
)
_BRAZIL = r"\([1-9][0-9]\) ?(?:9[0-9]{4}|[2-5][0-9]{3})[ \-][0-9]{4}"  # (11) 91234-5678
_DECIMAL = re.compile(r"[0-9]+\.[0-9]{1,7}", re.ASCII)               # after "+": a coordinate such as +48.856613


def _phone(body: str) -> re.Pattern[str]:
    """The first look-ahead only makes the scan fast: every form starts with "+", "(" or a digit."""
    return re.compile(r"(?=[+(0-9])" + _PHONE_BEFORE + body + _PHONE_AFTER, re.ASCII)


def _international_ok(match: re.Match[str]) -> bool:
    """Digit count of the listed country, else the E.164 range of 8-15 digits. Not a decimal number."""
    if _DECIMAL.fullmatch(match["number"]):
        return False
    digits = _digits(match["number"].replace("(0)", ""))
    for size in (1, 2, 3):
        limits = _NATIONAL_DIGITS.get(digits[:size])
        if limits is not None:
            return limits[0] <= len(digits) - size <= limits[1]
    return 8 <= len(digits) <= 15


def _trunk_zero_ok(match: re.Match[str]) -> bool:
    """9-12 digits: shorter is a date such as 01-02-2024, longer is not a national number."""
    return 9 <= len(_digits(match.group())) <= 12


_RULES = (
    _Rule("EMAIL", _EMAIL),
    _Rule("FINANCIAL", _iban_pattern(), _iban_checksum_ok),
    _Rule("FINANCIAL", _CARD, _card_ok),
    _Rule("IP_ADDRESS", _IPV4, _ipv4_ok),
    _Rule("IP_ADDRESS", _IPV6, _ipv6_ok),
    _Rule("IP_ADDRESS", _MAC),
    _Rule("PHONE", _phone(_PLUS), _international_ok),
    _Rule("PHONE", _phone(_ZERO_ZERO), _international_ok),
    _Rule("PHONE", _phone(_TRUNK_ZERO), _trunk_zero_ok),
    _Rule("PHONE", _phone(_FRENCH_DOTS)),
    _Rule("PHONE", _phone(_NORTH_AMERICA)),
    _Rule("PHONE", _phone(_IBERIAN)),
    _Rule("PHONE", _phone(_ITALIAN_MOBILE)),
    _Rule("PHONE", _phone(_BRAZIL)),
)


def find_spans(text: str) -> list[Span]:
    """All rule matches in reading order. Where two overlap, the earlier and longer one stays."""
    found = sorted(
        (
            Span(match.start(), match.end(), rule.label)
            for rule in _RULES
            for match in rule.pattern.finditer(text)
            if rule.accept is None or rule.accept(match)
        ),
        key=lambda span: (span.start, -span.end),
    )
    kept: list[Span] = []
    for span in found:
        if not kept or span.start >= kept[-1].end:
            kept.append(span)
    return kept


class RegexRules:
    name = NAME

    def detect(self, texts: list[str]) -> list[list[Span]]:
        return [find_spans(text) for text in texts]


def load(threads: int = 4) -> RegexRules:
    return RegexRules()
