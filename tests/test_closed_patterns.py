"""Tests of src/piily/synth/closed_patterns.py: each pattern finds its value outside the spans and leaves its look-alike alone."""

import pytest

from piily.synth import closed_patterns, taxonomy
from piily.types import Span

UUID = "3f2a9c1e-7b4d-4e8a-9c6f-1d2e3f4a5b6c"
HEX_24, HEX_32 = "a3f91c0d77e2b84a6c15d09e", "9bb0021b6b4ae7d5a6100bd3f2c1e0aa"
UDI = "(01)04012345678901(17)271231(10)A213B1(21)SN482917"

# A made-up value in the Google client-secret shape. It is built from two parts so that secret scanners do not flag it.
_GOOGLE_SECRET = "GOCSPX-" + "k7Qz9mW2xLp4vT9qR3sB8nD1fH6j"
# (pattern name, text, the value that the pattern must find)
POSITIVES = [
    ("basic_auth", "GET /v1/me HTTP/1.1\nAuthorization: Basic dXNlcjpwYXNz\nAccept: */*", "dXNlcjpwYXNz"),
    ("basic_auth", '{"headers": {"authorization": "Basic YW5hOlNvbGVpbDIwMjQh"}}', "YW5hOlNvbGVpbDIwMjQh"),
    ("basic_auth", "curl -H 'Authorization: Basic dXNlcjpwYXNzd29yZA==' https://api.shop.example", "dXNlcjpwYXNzd29yZA=="),
    ("client_secret", "client_id=shop-web\nclient_secret=9bb0021b6b4ae7d5a6100bd3f2c1", "9bb0021b6b4ae7d5a6100bd3f2c1"),
    ("client_secret", f'"clientSecret": "{_GOOGLE_SECRET}"', _GOOGLE_SECRET),
    ("client_secret", "OAUTH_CLIENT_SECRET: k7Qz9mW2xLp4vT9q", "k7Qz9mW2xLp4vT9q"),
    ("loan_number", "Your loan account no. 4829175603 is in arrears.", "4829175603"),
    ("loan_number", "Mortgage number: 482917-5603", "482917-5603"),
    ("loan_number", "Ihre Darlehensnummer 4829175603 bitte angeben.", "4829175603"),
    ("loan_number", "Numéro de prêt : 48291756", "48291756"),
    ("loan_number", "N.º de préstamo 4829175603", "4829175603"),
    ("loan_number", "numero del mutuo 4829175603, rata di marzo", "4829175603"),
    ("loan_number", "Número do empréstimo: 4829175603", "4829175603"),
    ("health_order_number", "Patient seen in clinic. Accession no. 24-H-048291, specimen received.", "24-H-048291"),
    ("health_order_number", "Pharmacy copy. Prescription number: RX-4829175", "RX-4829175"),
    ("health_order_number", "Labor Dr. Kern, Auftragsnummer 2024-118293", "2024-118293"),
    ("health_order_number", "Laboratoire : numéro de prélèvement 2411-04829", "2411-04829"),
    ("health_order_number", "Farmacia: n.º de receta 48291756-A", "48291756-A"),
    ("person_record_id", f"GET /api/users/{UUID}/orders", UUID),
    ("person_record_id", f"user_id={UUID} action=login", UUID),
    ("person_record_id", f'"memberId": "{HEX_24}"', HEX_24),
    ("person_record_id", f'"subject": {{"reference": "Patient/{UUID}"}}', UUID),
    ("person_record_id", f"customer-id: {HEX_32}", HEX_32),
    ("udi", f"Patient implant: {UDI} (left hip)", UDI),
    ("udi", "Clinic pump +H123PARTNO1234567/$$3271231LOT123/SSN482917 in use", "+H123PARTNO1234567/$$3271231LOT123/SSN482917"),
    ("medical_code", "Diagnosis (ICD-10): E11.9", "E11.9"),
    ("medical_code", "CIM-10 : F32.1", "F32.1"),
    ("medical_code", "Código CIE-10 adicional: E66.9", "E66.9"),
    ("medical_code", "ICD-10-GM I64", "I64"),
    ("medical_code", "ICD-10 secondary diagnosis: I10", "I10"),
    ("medical_code", "Metformin (ATC A10BA02) 850 mg", "A10BA02"),
    ("medical_code", "Glucose, LOINC 2345-7, 5.4 mmol/L", "2345-7"),
    ("booking_reference", "Your flight to Lisbon: booking reference K7WQ3M.", "K7WQ3M"),
    ("booking_reference", "PNR: QWHTZK", "QWHTZK"),
    ("booking_reference", "Hotel Adler, Bestätigungsnummer 4829175603", "4829175603"),
    ("booking_reference", "Votre vol AF1234, référence de réservation : K7WQ3M", "K7WQ3M"),
    # the misses that the review of wave 3 found (results/logs/v2_build/review3-writer/probes.json)
    ("basic_auth", 'proxy_set_header Authorization "Basic dXNlcjpwYXNzMTIz";', "dXNlcjpwYXNzMTIz"),
    ("basic_auth", 'headers.set("Authorization", "Basic cGFvbG86c2VncmV0bzE=")', "cGFvbG86c2VncmV0bzE="),
    ("basic_auth", "Authorization: Basic QUJDREVGR0g=", "QUJDREVGR0g="),  # capitals alone: the padding shows the Base64
    ("client_secret", "az login --client-secret 7dK29sLqP0xM3vB8 --tenant shop", "7dK29sLqP0xM3vB8"),
    ("client_secret", "<clientSecret>7dK29sLqP0xM3vB8</clientSecret>", "7dK29sLqP0xM3vB8"),
    ("client_secret", 'clientSecret = "Zt7~Qp2.wX9_rL4mN8"', "Zt7~Qp2.wX9_rL4mN8"),  # a dot inside a secret is no path of the code
    ("loan_number", "Darlehensvertrag Nr. 4410098273", "4410098273"),
    ("loan_number", "Prêt immobilier n° 4410098273", "4410098273"),
    ("loan_number", "préstamo hipotecario n.º 4410098273", "4410098273"),
    ("loan_number", "mutuo n. 4410098273 presso la filiale", "4410098273"),
    ("loan_number", "Mortgage account number 55-0192-88431", "55-0192-88431"),  # three groups that are no phone number
    ("health_order_number", "Laboratoire, ordonnance n° 2024-778812", "2024-778812"),
    ("health_order_number", "Farmacia: receta n.º 48291756", "48291756"),
    ("health_order_number", '{"patient": "x", "accession_number": "24-H-048291"}', "24-H-048291"),
    ("person_record_id", f"kunden_id={UUID}", UUID),
    ("person_record_id", f"id_usuario: {UUID}", UUID),
    ("person_record_id", f"id_utilisateur={UUID}", UUID),
    ("person_record_id", f'"id_paziente": "{UUID}"', UUID),
    ("medical_code", "code CIM 10 principal : F32.1", "F32.1"),
    ("medical_code", "ICD-Code: J06.9 G", "J06.9 G"),
    ("medical_code", "ICD: J45.9", "J45.9"),
    ("booking_reference", "PNR: ABC123", "ABC123"),  # after a cue of travel alone the shape of a flight number is a record locator
    ("booking_reference", "Volo AZ610. Codice di prenotazione: KL8M2P", "KL8M2P"),
    ("booking_reference", "Flight to Rome, booking reference (PNR) KL8M2P", "KL8M2P"),
    ("booking_reference", "Your flight. Reservation code - XK9P2L", "XK9P2L"),
    ("booking_reference", "Il treno parte alle 9. Numero di prenotazione (PNR): KL8M2P", "KL8M2P"),
]

# (pattern name, text): the look-alike of the pattern, which has no label and gives no hit
LOOKALIKES = [
    ("basic_auth", "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.e30.abc123"),  # a token of another class, which the reviewers judge
    ("basic_auth", 'WWW-Authenticate: Basic realm="staging"'),
    ("basic_auth", "Authorization: Basic ${BASIC_TOKEN}"),
    ("client_secret", "client_id=shop-web-4829175603"),  # the client id next to the secret
    ("client_secret", "token_endpoint_auth_method: client_secret_basic"),
    ("client_secret", "client_secret=${OAUTH_SECRET}"),
    ("client_secret", "client_secret: ********"),
    ("client_secret", "    clientSecret: azureClientSecret,"),  # wide_r3_6k-en-000694: a name of the code
    ("client_secret", "  client_secret = local.azure_clientgeheimnis"),  # wide_r2_6k-de-000300
    ("loan_number", "Loan amount: 25000000, term 240 months"),
    ("loan_number", "the number of loans rose to 4829175603"),
    ("health_order_number", "Patient leaflet. Lot number: 24-H-048291"),  # a lot number
    ("health_order_number", "Library catalogue, accession no. 1998-0482917"),  # no health document
    ("health_order_number", "Your order number 4829175603 has shipped."),
    ("person_record_id", f"trace_id={UUID} span_id=9bb0021b6b4ae7d5"),  # a trace id
    ("person_record_id", f"X-Request-Id: {UUID}"),
    ("person_record_id", f"client_id={UUID}"),
    ("person_record_id", f"GET /api/orders/{UUID}"),
    ("person_record_id", "user_id=48291"),  # a counter: the reviewers judge it
    ("udi", "Stock: (01)04012345678901(17)271231(10)A213B1"),  # a model and a lot, no serial part
    ("udi", "LOT A213B1, REF 4012345"),
    ("udi", '"scan": "(01)09506000134352(10)LOT4471B(11)260302(17)281231(21)88213", "trackingNumber": "RA5776"'),  # wide_r3_6k-en-000187: a parcel
    ("medical_code", "Coded with ICD-10, chapter IX."),  # the name of the system alone
    ("medical_code", "Seat E11, gate B20, road A10, vitamin B12."),  # the shape without the cue
    ("medical_code", "Lot 2345-7, pages 12-3"),
    ("medical_code", "ICD-10-GM 2024 is in use."),
    ("medical_code", "The ICD-10 list is long. Seat E11 is free."),  # a sentence end between the name and the shape
    ("booking_reference", "Flight number: AF1234, seat 23A"),  # a flight number
    ("booking_reference", "Your flight: booking reference LH2034 was the flight, sorry."),
    ("booking_reference", "Table for two at Chez Paul, booking reference K7WQ3M."),  # a restaurant: REFERENCE_NUMBER, the reviewers judge it
    ("booking_reference", "PNR RECORD DUMP - HOTEL RESERVATION"),  # wide_r2_6k-en-000843: a word in capitals
    ("booking_reference", "HDR REGISTRO PNR CREADO 2026-04-18"),  # wide_r3_6k-es-000561
    # the wrong hits that the review of wave 3 found (results/logs/v2_build/review3-writer/probes.json, replay_old.json)
    ("booking_reference", "PNR 2024-07-19\nRLOC TFQBWF"),  # wide_pilot4-es-000054: a date after the cue, before the annotator gave it a span
    ("booking_reference", "For your hotel call our reservation number 1-800-555-0199"),  # a phone number
    ("booking_reference", "Train to Lyon. Booking number: 0800-123-456"),
    ("booking_reference", "PNR: CLOSED"),  # a word of state in capitals
    ("booking_reference", "Record locator: ACTIVE"),
    ("booking_reference", "Buchungscode: STORNO"),
    ("loan_number", "Loan ID 2024-03-15"),
    ("loan_number", "Mortgage number: 0800-123-4567"),
    ("loan_number", "numéro de crédit d'impôt 20240315"),
    ("health_order_number", "Hospital: order number 2024-03-12"),
    ("health_order_number", "Patient. Order no.: 1-800-555-0199"),
    ("health_order_number", "Clínica. Orden n.º 12 del día"),
    ("health_order_number", "Clinic log evento=click slot=1 sample_id=9774d56d682e549c user=-"),  # wide_r2_6k-es-000782: the id of a sample of a log
    ("health_order_number", "Farmacia, help desk. Richiesta n.: efb59755-4157-4d00-80b8-288a805a9e7d"),  # wide_r2_6k-it-000295: a UUID
    ("basic_auth", "Authorization: Basic authentication is required"),  # words after the name of the scheme
    ("basic_auth", "Authorization: Basic credentials were rejected by the proxy"),
    ("basic_auth", "Authorization: Basic REDACTED"),
    ("basic_auth", "Authorization: Basic base64encodedcredentials"),
    ("basic_auth", "Authorization: Basic Zugangsdaten fehlen"),
    ("basic_auth", "Authorization: Basic identifiants manquants"),
    ("client_secret", "client_secret=process.env.OAUTH2_SECRET"),  # a reference to the secret: a name of the code with a digit
    ("client_secret", "client_secret=settings.AUTH0_CLIENT_SECRET"),
    ("client_secret", "client_secret: vault:secret/data/oauth2#client_secret"),
    ("client_secret", "client_secret=%CLIENT_SECRET_2%"),
    ("client_secret", "client_secret=secretKeyRef:oauth2-credentials"),
    ("person_record_id", '"user_id": "00000000-0000-0000-0000-000000000000"'),  # the nil UUID names no one
    ("person_record_id", f"id_pedido: {UUID}"),  # the id of an order
    ("medical_code", "ICD und Vitamin B12 kontrolliert"),  # ICD alone is also the heart device (implantable cardioverter-defibrillator)
    ("medical_code", "ICD Medtronic Evera D31 implanted"),
    ("medical_code", "ICD implantation Z95 planned"),
    ("medical_code", "ICD check: R93 lead"),
    ("medical_code", "ICD shock at T12 level"),
]


def test_every_pattern_has_a_positive_and_a_lookalike():
    assert {name for name, _, _ in POSITIVES} == {name for name, _ in LOOKALIKES} == set(closed_patterns.PATTERN_NAMES)
    assert len(closed_patterns.PATTERN_NAMES) == 8
    assert closed_patterns.PATTERN_NAMES == tuple(closed_patterns.PATTERNS)  # one table: hits() reads the names from it
    assert {name for name, pattern in closed_patterns.PATTERNS.items() if pattern.health_only} == {"health_order_number", "udi"}


@pytest.mark.parametrize("name, text, value", POSITIVES)
def test_a_closed_value_outside_the_spans_is_a_hit(name, text, value):
    start = text.index(value)
    assert closed_patterns.hits(text, []) == [(start, start + len(value), name)]
    assert closed_patterns.hits(text, [Span(start, start + len(value), "URL")]) == []  # the value has a span
    assert closed_patterns.hits(text, [Span(start + 2, start + 4, "URL")]) == []  # a span on a part of it: a labelled value holds it
    elsewhere = Span(0, 2, "URL") if start >= 2 else Span(len(text) - 2, len(text), "URL")
    assert closed_patterns.hits(text, [elsewhere]) == [(start, start + len(value), name)]


@pytest.mark.parametrize("name, text", LOOKALIKES)
def test_the_lookalike_of_a_pattern_is_no_hit(name, text):
    assert closed_patterns.hits(text, []) == []


def test_every_code_of_a_list_after_its_system_is_a_hit():
    text = "ICD-10 codes: E11.9, I10 and M54.5 G; ATC: N02BE01 / A10BA02. Seat E11."
    assert [(text[start:end], name) for start, end, name in closed_patterns.hits(text, [])] == [
        ("E11.9", "medical_code"), ("I10", "medical_code"), ("M54.5 G", "medical_code"), ("N02BE01", "medical_code"), ("A10BA02", "medical_code")]


def test_an_order_number_counts_only_in_a_health_document():
    text = "Order number: 2024-118293"
    assert closed_patterns.hits(text, []) == []
    health = [Span(0, 5, "HEALTH_CONDITION")]  # a span of a health class elsewhere makes the document one of health
    assert closed_patterns.hits("Cough. " + text, health) == [(21, 32, "health_order_number")]
    spanish = "Paciente: n.º de orden 2024-118293"  # a word of care in the text does the same
    assert closed_patterns.hits(spanish, []) == [(spanish.index("2024"), len(spanish), "health_order_number")]
    assert closed_patterns.is_health_document("Die Patientin kam um 9 Uhr.", []) and closed_patterns.is_health_document("Lab results attached.", [])
    assert not closed_patterns.is_health_document("Invoice for the shop.", [Span(0, 7, "REFERENCE_NUMBER")])
    assert closed_patterns.HEALTH_CLASSES <= set(taxonomy.CLASS)


def test_the_hits_stand_in_the_order_of_the_text_and_each_once():
    text = f"Authorization: Basic dXNlcjpwYXNz\nuser_id={UUID}\nPNR: QWHTZK and PNR K7WQ3M\nICD-10: E11.9"
    found = closed_patterns.hits(text, [])
    assert [name for _, _, name in found] == ["basic_auth", "person_record_id", "booking_reference", "booking_reference", "medical_code"]
    assert found == sorted(found) and len(set(found)) == len(found)
