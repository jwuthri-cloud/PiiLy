"""regex_rules: each pattern must find its forms and must leave the look-alikes alone."""

import time

import pytest

from piily.detectors import regex_rules
from piily.policy import MUST_MASK


def found(text: str) -> list[tuple[str, str]]:
    (spans,) = regex_rules.load(threads=2).detect([text])
    return [(text[span.start:span.end], span.label) for span in spans]


def assert_whole(value: str, label: str) -> None:
    """The value is found as one span, alone and inside a sentence."""
    assert found(value) == [(value, label)]
    assert found(f"Please note: {value}. Thank you") == [(value, label)]
    assert found(f"({value})\n") == [(value, label)]


def test_detector_contract():
    detector = regex_rules.load(threads=2)
    assert regex_rules.NAME == detector.name == "regex_rules"
    assert detector.detect([]) == []
    assert detector.detect(["", "no personal data here"]) == [[], []]
    assert {rule.label for rule in regex_rules._RULES} <= MUST_MASK


def test_spans_are_sorted_and_do_not_overlap():
    text = "a@b.org, +49 30 1234567, 192.168.0.12, 4111 1111 1111 1111, DE89 3704 0044 0532 0130 00, c@d.net"
    (spans,) = regex_rules.load().detect([text])
    assert [span.label for span in spans] == ["EMAIL", "PHONE", "IP_ADDRESS", "FINANCIAL", "FINANCIAL", "EMAIL"]
    assert all(left.end <= right.start for left, right in zip(spans, spans[1:]))


# --- e-mail ----------------------------------------------------------------------------

@pytest.mark.parametrize("value", [
    "maria.lopez@example.com",
    "g.bianchi@example.it",
    "first.last+tag@sub.example.co.uk",
    "neil_99@mail-server.example.org",
    "jörg.müller@müller-gmbh.de",
    "andré@exemple.fr",
    "A1@B2.IO",
])
def test_email_is_found(value):
    assert_whole(value, "EMAIL")


def test_email_edges():
    assert found("mailto:bob@example.com") == [("bob@example.com", "EMAIL")]
    assert found("<bob@example.com>, \"ann@example.org\";") == [("bob@example.com", "EMAIL"), ("ann@example.org", "EMAIL")]
    assert found("- bob@example.com\n-ann@example.org") == [("bob@example.com", "EMAIL"), ("ann@example.org", "EMAIL")]
    assert found("Write to ...bob@example.com.") == [("bob@example.com", "EMAIL")]
    # markup and form blanks: the "_" next to the address is not part of it
    assert found("_bob@example.com_ or __ann@example.org__") == [("bob@example.com", "EMAIL"), ("ann@example.org", "EMAIL")]
    assert found("E-mail: bob@example.com____ Tel: ____") == [("bob@example.com", "EMAIL")]
    assert found("first_last@example.com") == [("first_last@example.com", "EMAIL")]


@pytest.mark.parametrize("text", [
    "@handle", "follow @maria_lopez on the site", "user@", "a @ b", "foo@bar", "x@y.1", "user@localhost",
    "bob@example.com2", "price@5.99", "5 apples @ 0.50 each", "@property", "name@.com", "bob@example.c",
    "logo@2x.png", "react@18.2.0", "weights = a@b.T", "bob@mail.my_domain", "bob@example.com_2",
    "x" * 65 + "@example.com",
])
def test_email_look_alikes_are_not_matched(text):
    assert found(text) == []


# --- IBAN ------------------------------------------------------------------------------

# One example per country, as printed in the SWIFT IBAN registry.
REGISTRY_IBANS = [
    "AD12 0001 2030 2003 5910 0100", "AE07 0331 2345 6789 0123 456", "AL47 2121 1009 0000 0002 3569 8741",
    "AT61 1904 3002 3457 3201", "AZ21 NABZ 0000 0000 1370 1000 1944", "BA39 1290 0794 0102 8494",
    "BE68 5390 0754 7034", "BG80 BNBG 9661 1020 3456 78", "BH67 BMAG 0000 1299 1234 56",
    "BR18 0036 0305 0000 1000 9795 493C 1", "BY13 NBRB 3600 9000 0000 2Z00 AB00", "CH93 0076 2011 6238 5295 7",
    "CR05 0152 0200 1026 2840 66", "CY17 0020 0128 0000 0012 0052 7600", "CZ65 0800 0000 1920 0014 5399",
    "DE89 3704 0044 0532 0130 00", "DK50 0040 0440 1162 43", "DO28 BAGR 0000 0001 2124 5361 1324",
    "EE38 2200 2210 2014 5685", "EG38 0019 0005 0000 0000 2631 8000 2", "ES91 2100 0418 4502 0005 1332",
    "FI21 1234 5600 0007 85", "FO62 6460 0001 6316 34", "FR14 2004 1010 0505 0001 3M02 606",
    "GB29 NWBK 6016 1331 9268 19", "GE29 NB00 0000 0101 9049 17", "GI75 NWBK 0000 0000 7099 453",
    "GL89 6471 0001 0002 06", "GR16 0110 1250 0000 0001 2300 695", "GT82 TRAJ 0102 0000 0012 1002 9690",
    "HR12 1001 0051 8630 0016 0", "HU42 1177 3016 1111 1018 0000 0000", "IE29 AIBK 9311 5212 3456 78",
    "IL62 0108 0000 0009 9999 999", "IS14 0159 2600 7654 5510 7303 39", "IT60 X054 2811 1010 0000 0123 456",
    "JO94 CBJO 0010 0000 0000 0131 0003 02", "KW81 CBKU 0000 0000 0000 1234 5601 01", "KZ86 125K ZT50 0410 0100",
    "LB62 0999 0000 0001 0019 0122 9114", "LI21 0881 0000 2324 013A A", "LT12 1000 0111 0100 1000",
    "LU28 0019 4006 4475 0000", "LV80 BANK 0000 4351 9500 1", "MC58 1122 2000 0101 2345 6789 030",
    "MD24 AG00 0225 1000 1310 4168", "ME25 5050 0001 2345 6789 51", "MK07 2501 2000 0058 984",
    "MR13 0002 0001 0100 0012 3456 753", "MT84 MALT 0110 0001 2345 MTLC AST0 01S",
    "MU17 BOMM 0101 1010 3030 0200 000M UR", "NL91 ABNA 0417 1643 00", "NO93 8601 1117 947",
    "PK36 SCBL 0000 0011 2345 6702", "PL61 1090 1014 0000 0712 1981 2874", "PS92 PALS 0000 0000 0400 1234 5670 2",
    "PT50 0002 0123 1234 5678 9015 4", "QA58 DOHB 0000 1234 5678 90AB CDEF G", "RO49 AAAA 1B31 0075 9384 0000",
    "RS35 2600 0560 1001 6113 79", "SA03 8000 0000 6080 1016 7519", "SE45 5000 0000 0583 9825 7466",
    "SI56 2633 0001 2039 086", "SK31 1200 0000 1987 4263 7541", "SM86 U032 2509 8000 0000 0270 100",
    "TN59 1000 6035 1835 9847 8831", "TR33 0006 1005 1978 6457 8413 26", "UA21 3223 1300 0002 6007 2335 6600 1",
    "VA59 0011 2300 0012 3456 78", "VG96 VPVG 0000 0123 4567 8901", "XK05 1212 0123 4567 8906",
]


def test_every_iban_country_has_a_registry_example():
    assert sorted(iban[:2] for iban in REGISTRY_IBANS) == sorted(regex_rules._IBAN_LENGTHS)


@pytest.mark.parametrize("iban", REGISTRY_IBANS)
def test_registry_iban_is_found_grouped_and_compact(iban):
    assert_whole(iban, "FINANCIAL")
    assert_whole(iban.replace(" ", ""), "FINANCIAL")


def test_iban_edges():
    assert found("IBAN FR76 3000 6000 0112 3456 7890 189 BIC AGRIFRPP") == [("FR76 3000 6000 0112 3456 7890 189", "FINANCIAL")]
    assert found("IBAN:DE89 3704 0044 0532 0130 00") == [("DE89 3704 0044 0532 0130 00", "FINANCIAL")]


@pytest.mark.parametrize("text", [
    "GB82 WEST 1234 5698 7654 33",          # wrong check digits
    "DE89 3704 0044 0532 0130 01",
    "DE8937040044053201300",                # one character short
    "DE893704004405320130000",              # one character long
    "XX89 3704 0044 0532 0130 00",          # no such country
    "US89 3704 0044 0532 0130 00",
    "de89370400440532013000",               # lower case
    "ADE89370400440532013000",              # inside a longer code
    "DE89-3704-0044-0532-0130-00",          # hyphens
    "DE89  3704  0044  0532  0130  00",     # two spaces
    "SKU FR7630006000011234567890188",
])
def test_iban_look_alikes_are_not_matched(text):
    assert [label for _, label in found(text)] == []


# --- payment card ----------------------------------------------------------------------

@pytest.mark.parametrize("number", [
    "4111111111111111", "4012888888881881", "4222222222222", "4242424242424242",  # Visa
    "5555555555554444", "5105105105105100", "2223003122003222", "2720990000000007",  # Mastercard
    "378282246310005", "371449635398431",  # American Express
    "30569309025904", "38520000023237", "36227206271667",  # Diners Club
    "3530111333300000", "3566002020360505",  # JCB
    "6011111111111117", "6011000990139424", "6200000000000005", "6759649826438453", "5019717010103742",
])
def test_card_test_number_is_found(number):
    assert_whole(number, "FINANCIAL")


@pytest.mark.parametrize("number", [
    "4111 1111 1111 1111", "4111-1111-1111-1111", "5555 5555 5555 4444", "3782 822463 10005",
    "3782-822463-10005", "3056 930902 5904",
])
def test_grouped_card_is_found(number):
    assert_whole(number, "FINANCIAL")


def test_card_edges():
    assert found("Card #4111111111111111, exp 12/26, CVV 123") == [("4111111111111111", "FINANCIAL")]
    assert found("4111 1111 1111 1111 12/26 123") == [("4111 1111 1111 1111", "FINANCIAL")]
    assert found("2024-05-01 4111111111111111 49.99") == [("4111111111111111", "FINANCIAL")]


@pytest.mark.parametrize("text", [
    "4111111111111112", "4111 1111 1111 1112",        # Luhn fails
    "1234567812345670",                                # Luhn passes, no issuer starts with 1
    "0000000000000000", "9999999999999995",
    "1700000000000", "1700000000000000", "1700000000000000000",  # time stamps in ms, µs, ns
    "20240512103000123",                               # date and time as one run
    "41111111111111111111",                            # 20 digits
    "12345678901234567890123456789012345678901234567890",
    "4111 1111 1111 1111 1111",                        # five groups: a longer number
    "1234 4111 1111 1111 1111",
    "4111-1111-1111-1111-1111",
    "4111 1111-1111 1111",                             # mixed separators
    "4111  1111  1111  1111",
    "0.4111111111111111", "4111111111111111.50",       # decimals
    "+4111111111111111",                               # phone-like
    "ID4111111111111111", "4111111111111111A", "ref=4111111111111111", "/4111111111111111",
    "order 4111111111111111-2",
    "411111111111",                                    # 12 digits
    "5555555555554444" + "0",                          # Mastercard is 16 digits only
    "378282246310005" + "1",                           # American Express is 15 digits only
])
def test_card_look_alikes_are_not_matched(text):
    assert found(text) == []


# --- IP and MAC addresses --------------------------------------------------------------

@pytest.mark.parametrize("value", [
    "192.168.1.10", "10.0.0.1", "172.16.254.1", "255.255.255.0", "8.8.8.10", "203.0.113.7",
    "2001:0db8:85a3:0000:0000:8a2e:0370:7334", "2001:db8:85a3::8a2e:370:7334", "2001:db8::1",
    "2A01:CB00:A3F:1:2:3:4:5", "fe80::1ff:fe23:4567:890a",
    "00:1A:2B:3C:4D:5E", "00:11:22:33:44:55", "00-1A-2B-3C-4D-5E", "aa-bb-cc-dd-ee-ff",
])
def test_ip_or_mac_address_is_found(value):
    assert_whole(value, "IP_ADDRESS")


def test_ip_edges():
    assert found("http://192.168.1.10:8080/admin") == [("192.168.1.10", "IP_ADDRESS")]
    assert found("net 10.20.0.0/16 and [2001:db8::8a2e:370:7334]:443") == [
        ("10.20.0.0", "IP_ADDRESS"), ("2001:db8::8a2e:370:7334", "IP_ADDRESS")]
    assert found("from 192.168.1.10.") == [("192.168.1.10", "IP_ADDRESS")]


@pytest.mark.parametrize("text", [
    "1.2.3", "10.2.3", "version 1.2.3", "v1.2.3.4", "v10.0.0.1", "release-10.0.0.1", "openssl-1.1.1.20",
    "version 10.0.0.1", "Version 10.0.0.1", "versión 10.2.0.1", "versione 10.2.0.1", "versão 10.2.0.1",
    "1.2.3.4", "3.2.1.4", "see section 4.2.1.3", "8.8.8.8",      # four one-digit parts
    "10.0.19045.3803", "120.0.6099.109",                          # build numbers
    "256.1.1.1", "1.1.1.256", "192.168.1", "192.168.1.1.5", "1.192.168.1.1", "192.168.01.1", "01.02.03.04",
    "12.05.2024", "12.05.24", "1.000.000.000", "1.234.567.890", "3.14159", "192.168.1.10a", "a192.168.1.10",
    "192,168,1,10",
])
def test_ipv4_look_alikes_are_not_matched(text):
    assert found(text) == []


@pytest.mark.parametrize("text", [
    "12:34:56", "10:30", "10:30:45:12", "2024-05-12T10:30:00", "12:30:45.123",   # times
    "std::vector", "Foo::Bar::Baz", "a::b", "dead::beef", "12::30", "::1", "fe80::1", "::",
    "1:2:3:4:5:6:7", "1:2:3:4:5:6:7:8:9", "2001:db8::85a3::7334", "2001:db8:85a3:0:0:8a2e:370g:7334",
    "x2001:db8::8a2e:370:7334", "2001:db8::8a2e:370:7334x",
    "16:27:ac:a5:76:28:2d:36:63:1b:56:4d:eb:df:a6:48",          # key fingerprint
])
def test_ipv6_look_alikes_are_not_matched(text):
    assert found(text) == []


@pytest.mark.parametrize("text", [
    "00:1A:2B:3C:4D", "00:1A:2B:3C:4D:5E:6F", "00:1A:2B:3C:4D:5G", "00:1A-2B:3C-4D:5E", "0:1A:2B:3C:4D:5E",
    "12-34-56-78-90-12", "01-23-45-67-89-01",                  # digit pairs with hyphens: no hex letter
    "001a.2b3c.4d5e", "x00:1A:2B:3C:4D:5E", "00:1A:2B:3C:4D:5Ex",
    "ab-cd-ef-ab-cd", "12:34:56:78:90",
])
def test_mac_look_alikes_are_not_matched(text):
    assert found(text) == []


# --- phone numbers ---------------------------------------------------------------------

@pytest.mark.parametrize("value", [
    # international with "+"
    "+1 415 555 0134", "+1 (415) 555-0134", "+1-415-555-0134", "+14155550134", "+1-415-555-0134x123",
    "+1 202 555 0167 ext 12167",
    "+44 20 7946 0958", "+44 (0)20 7946 0958", "+44(0)1632 960123", "+447700900123",
    "+33 1 23 45 67 89", "+33 (0)1 23 45 67 89", "+33.1.23.45.67.89", "+33123456789",
    "+49 30 1234567", "+49 (0) 30 1234567", "+49(0)1234 567890", "+49 171/1234567", "+4915112345678",
    "+34 612 345 678", "+34 612 34 56 78", "+34912345678",
    "+39 06 12345678", "+39 333 1234567", "+351 912 345 678", "+351 21 234 5678",
    "+55 11 91234-5678", "+55 (11) 91234-5678", "+55 (011) 5350 0432",
    "+41 44 668 18 00", "+43 1 5880 10", "+32 2 555 12 12", "+352 26 12 34 56", "+353 1 234 5678",
    "+31 6 12345678", "+7 912 345-67-89", "+91 98765 43210",    # other countries: 8-15 digits
    # international with "00"
    "0049 30 1234567", "0033 1 23 45 67 89", "0034 612 345 678", "00351 912 345 678", "0044 20 7946 0958",
    "001-415-555-0134", "001-415-555-0134x1234",
    # national with a trunk zero: Germany, France, United Kingdom, Italy, Brazil
    "030 1234567", "030/1234567", "0221 / 123 45 67", "(030) 1234567", "0171-1234567", "089 1234-5678",
    "0171 1234567", "01512 3456789",
    "01 23 45 67 89", "06-12-34-56-78", "01.23.45.67.89", "01 23 45 67 89", "0800 123 456",
    "020 7946 0958", "0161 496 0123", "01632 960123", "(01632) 960123", "07700 900123",
    "06 12345678", "02 1234 5678", "0471 123456", "(011) 5350-0432",
    "02/20123456", "06 2012 3456",                           # 2012 is not a year here
    "+1.415.555.0134", "+33.612345678",                      # dots between groups; one dot before 8 or more digits
    # North America
    "(415) 555-0134", "(415)555-0134", "(415) 555 0134", "415-555-0134", "415.555.0134", "1-800-555-0199",
    "1 (415) 555-0134", "1-800-123-4567", "(415)555-0134x123", "415-555-0134 x123", "415.555.0134 ext. 22",
    # Spain and Portugal
    "612 345 678", "612-345-678", "612 34 56 78", "91 234 56 78", "912 34 56 78", "934-567-890",
    "912 345 678", "21 234 56 78", "21 234 5678",
    # Italy mobile, Brazil
    "333 1234567", "347-1234567", "347 123 4567", "347 12 34 567", "(11) 91234-5678", "(21) 3456-7890",
])
def test_phone_number_is_found(value):
    assert_whole(value, "PHONE")


def test_phone_edges():
    assert found("tel:+14155550134") == [("+14155550134", "PHONE")]
    assert found("Tel. 030 1234567 / 030 7654321") == [("030 1234567", "PHONE"), ("030 7654321", "PHONE")]
    assert found("Tél : 01 23 45 67 89, fax : 01 23 45 67 80") == [("01 23 45 67 89", "PHONE"), ("01 23 45 67 80", "PHONE")]
    assert found("+34 612 345 678") == [("+34 612 345 678", "PHONE")]  # not also the national form inside
    assert found("call 415-555-0134 or 415-555-0199.") == [("415-555-0134", "PHONE"), ("415-555-0199", "PHONE")]


@pytest.mark.parametrize("text", [
    # dates
    "12/05/2024", "2024-05-12", "12.05.2024", "01 02 2024", "05-12-2024", "01-02-2024", "1984-03-03",
    "03/03/1984 10:30", "01-02-2024 10:30", "01/02/2024", "01.02.2024", "2024/05/12", "05/2024", "12-2024",
    "3 de março de 1984", "le 01 02 2024 à 10 h", "2024-05-12 2024-06-13", "1990-1995", "01.01.1990-31.12.1995",
    # a date with a leading zero, then a number
    "le 01-02-2024 10 h", "am 05-12-2024 15 Teilnehmer", "05-12-2024 250", "01 02 2024 123", "05-12-2024-001",
    "09-11-2001 2977 victims", "03 03 1984 12 34", "en 05/2024 150 personas", "exp 05/2027 123", "03-2005 2462",
    # amounts
    "1 234 567,89 €", "650 000 000 euros", "$1,234,567.89", "12.345.678,90", "612 345 000", "700 000 000",
    "+12 %", "+3.5", "-0.75", "EUR 912 345 678", "912 345 678 €", "912 345 678€", "745 173 774 EUR",
    "€ 612 345 678", "€612 345 678", "+12 345 678 €", "612.345.678", "912 345 678 euros", "12 345 678",
    "1 000 000", "21 234 567", "0,50", "0.4155550134",
    "+48.856613", "+40.7127760", "+12.3456789", "(+48.856613, +2.352222)",  # signed decimals, up to 7 decimal places
    # order numbers and other identifiers
    "Order #415-555-0134", "No. 123456789", "ref 2024-000123", "ticket 12345-678", "ID AB-030-1234567",
    "https://shop.example/order/415-555-0134", "id=415-555-0134", "SKU-612-345-678", "INV0301234567",
    "12 345 678 901",                                   # German tax identifier
    "12345678Z", "RSSMRA85T10A562S", "078-05-1120", "123-45-6789", "1 84 12 76 451 089 46",
    "978-3-16-148410-0", "0-306-40615-2", "756.1234.5678.97", "94105-1234", "123-456-7890", "555-123-4567",
    "415-123-4567", "28013 Madrid", "75002 Paris", "0012 3456 7890",
    # time stamps
    "12:34:56", "2024-05-12T10:30:00+0200", "2024-05-12T10:30:00+02:00", "UTC+0100", "GMT+1",
    "1700000000", "10:30-12:45", "20240512103000", "08:00 - 12:00", "10 30 45",
    # long digit runs and digit groups
    "12345678901234567890", "0301234567", "4155550134", "612345678", "+123456789012345678",
    "030 1234567 12 34 56 78 90", "12 030 1234567", "01 23 45 67 89 01 23", "1.2.3", "10.0.19045",
    # too few or too many digits for the country
    "+33 1 23 45 67", "+33 1 23 45 67 89 01", "+1 415 555 013", "+34 612 345", "0033 1 23 45", "001 415 555",
    "+1234567", "030 12345", "0044 1234 5678 9012 3456",
])
def test_phone_look_alikes_are_not_matched(text):
    assert found(text) == []


# --- several rules together ------------------------------------------------------------

def test_a_number_inside_another_match_is_not_reported_twice():
    assert found("john.415-555-0134@example.com") == [("john.415-555-0134@example.com", "EMAIL")]
    assert found("user@192.168.1.10") == [("192.168.1.10", "IP_ADDRESS")]


def test_comma_separated_fields():
    assert found("Maria,Lopez,34,4111111111111111,+1 415 555 0134,maria@example.com,10.0.0.12") == [
        ("4111111111111111", "FINANCIAL"), ("+1 415 555 0134", "PHONE"), ("maria@example.com", "EMAIL"),
        ("10.0.0.12", "IP_ADDRESS")]


@pytest.mark.parametrize("text, expected", [
    ("Hi, I'm Maria Lopez. Reach me at maria.lopez@example.com or +1 415 555 0134. My card is 4111 1111 1111 1111.",
     [("maria.lopez@example.com", "EMAIL"), ("+1 415 555 0134", "PHONE"), ("4111 1111 1111 1111", "FINANCIAL")]),
    ("Bonjour, je m'appelle Jean-Baptiste Lefèvre, j'habite au 12 rue de la Paix, 75002 Paris. "
     "Mon IBAN est FR76 3000 6000 0112 3456 7890 189.",
     [("FR76 3000 6000 0112 3456 7890 189", "FINANCIAL")]),
    ("Sehr geehrte Frau Müller-Westernhagen, Ihre Steuer-ID lautet 12 345 678 901. "
     "Rufen Sie uns unter 030 1234567 an.",
     [("030 1234567", "PHONE")]),
    ("O senhor João Silva nasceu em 3 de março de 1984 e mora na Rua das Flores 45, Lisboa.", []),
    ("La señora Carmen Rodríguez Fernández vive en Calle Mayor 8, 28013 Madrid; su DNI es 12345678Z.", []),
    ("Il dott. Giuseppe Bianchi (codice fiscale RSSMRA85T10A562S) risponde a g.bianchi@example.it.",
     [("g.bianchi@example.it", "EMAIL")]),
    ("The quarterly report shows revenue grew 12% in Europe. Apple and Orange were mentioned.", []),
    ("", []),
])
def test_sentences_in_six_languages(text, expected):
    assert found(text) == expected


def test_long_text_keeps_character_offsets():
    filler = "The committee met again and agreed on nothing new this week. " * 600
    text = filler + "Ask Maria Lopez at maria.lopez@example.com. " + filler
    (spans,) = regex_rules.load(threads=2).detect([text])
    assert [(span.start, span.label) for span in spans] == [(len(filler) + 19, "EMAIL")]
    assert text[spans[0].start:spans[0].end] == "maria.lopez@example.com"


# --- no catastrophic backtracking ------------------------------------------------------

@pytest.mark.parametrize("unit", [
    "a", "1", "é", " ", ".", "-", "@", "+", ":", "(", "1 ", "0 ", "01 ", "00 ", "0049 ", "+1 ", "+49 (0) ", "1.",
    "1:", "a:", "ab:", "00:1A:", "12-", "ab-", "a@", "a.", "a..", "a.-", "a@a.", "x@x.x", "(0", "(11) ",
    "(415) 555-", "4111 ", "FR76", "FR76 ", "DE", "612 ", "333 ", "1 2", "9 1", "1234 5678 ", "0123456789",
    "a__", "a@a.aa_", "01-02-", "01-02-2024 ", "+1.1", "(0)",
])
@pytest.mark.parametrize("tail", ["", "x", " z"])
def test_a_100000_character_line_is_fast(unit, tail):
    """Processor time of this process, so that a busy machine does not fail the test."""
    line = (unit * (100_000 // len(unit) + 1))[:100_000] + tail
    started = time.process_time()
    regex_rules.find_spans(line)
    assert time.process_time() - started < 0.5
