"""Nemotron-PII (NVIDIA): synthetic English documents with character spans for 55 PII types.

Source   https://huggingface.co/datasets/nvidia/Nemotron-PII, file data/test-00000-of-00001.parquet
         at the commit in REVISION (150,968,398 bytes). This is the official test split.
Licence  CC BY 4.0. Read on the dataset card (README.md of the same commit, section
         "License/Terms of Use"; the card also says "This dataset is ready for commercial use"):
         https://huggingface.co/datasets/nvidia/Nemotron-PII
         Attribution: Steier, Manoel, Haushalter, Van Segbroeck, "Nemotron-PII: Synthesized Data for
         Privacy-Preserving AI", NVIDIA, 2025.

Record format (measured on the whole test file)
- 100,000 rows: 50,000 `uid` values, each with one `locale` "us" document and one "intl" document
  (different texts). The card says "50k test"; the file has 100,000 rows. No uid and no text is
  shared with the train file.
- `spans` is a Python-literal string (single quotes, not JSON): a list of
  {"start", "end", "text", "label"}. `end` is exclusive and offsets are Python characters.
  `text` is not always the document text: it can be an int (age, cvv) or differ in letter case,
  so the loader uses the offsets and only checks `text` without case.
- All documents are English (Doc.lang "en"); the file has no language column.

Sampling
Rows are grouped by `domain` (29 values, 2,812 to 3,840 documents each). Each group is put in a
stable order (uid, locale) and shuffled with random.Random(seed). Documents are then taken one
per domain in turn (round-robin, domains in a shuffled order) until per_lang is reached. So the
domains differ by at most one document. `locale` and `document_format` are not stratified.

Label mapping: see LABEL_MAP (all 55 source labels). Choices that are not obvious:
- city, county, state, country -> LOCATION (OPTIONAL). The source uses these labels for any mention
  of a place, not only inside a postal address: 58% of city spans and 65% of state spans are more
  than 40 characters away from a street_address or postcode span. The label is ambiguous, so the
  OPTIONAL label is chosen. Only street_address and postcode are ADDRESS.
- coordinate -> LOCATION: a place, mostly a site or facility, not a street address.
- http_cookie -> OTHER: the label covers session tokens and also harmless cookies
  (`pref_layout=grid`), so it is ambiguous with SECRET. 57% of the cookie names look like a
  session, login or token cookie; the span also covers attributes such as `Path=/; Secure`.
- unique_id -> OTHER: the label covers person identifiers and also campaign, record and boarding
  pass identifiers, so it is ambiguous with ID_NUMBER.
- account_number -> FINANCIAL: mostly bank accounts; some are service accounts.
- biometric_identifier -> ID_NUMBER: the values are identifier strings (`BIO-7452986310`).
- device_identifier, mac_address -> IP_ADDRESS; fax_number -> PHONE; vehicle_identifier (VIN) and
  license_plate -> ID_NUMBER; cvv -> FINANCIAL; pin -> SECRET; time and date_time -> DATE.

Known limits
- English only. Synthetic text and synthetic labels: there is no human check of the gold spans.
- In-distribution for detectors trained on the Nemotron-PII train split (same generator, same
  label style). Do not compare their scores here with detectors that never saw this data.
- Gold noise in MUST_MASK labels creates false misses. Measured with crude tests on the whole file:
  0.5% of email spans have no "@" (`via email`), 1.6% of password spans contain a space
  (`Temporary Password`), 1.0% of street_address spans have no digit (`Property Address`),
  0.6% of postcode spans have no digit (`Zip Code`). Over all MUST_MASK labels such shape tests
  flag 0.3% of the spans and of the characters (1,432 of 451,624 spans), so miss rates have a
  floor of that order. Blank form fields (`______`) are sometimes labelled: date, state, county,
  and 48 spans with a MUST_MASK label (street_address 31, postcode 9, password 5, email 3).
- The source labels every occurrence of a value, sometimes without regard to letter case or
  word boundaries (`he` for the name He, `in` for the state IN). 75 email spans end with the
  sentence period and 17 ipv6 spans end with ":".
- Unannotated PII inflates the over-mask numbers a little. 396 of 6,103 values written after
  "SSN" or "social security number" have no gold span (6.5%, in 370 documents). Also without a
  span: 160 of 8,058 IPv4-shaped values (gateways, subnet masks) and 117 of 18,216 US-format
  phone numbers (mostly dummy numbers such as 555-123-4567). 584 of the 100,000 documents have
  a value found by a regular expression (email, SSN, IPv4, US phone, MAC address, 16-digit
  card, "Dr. Name") without any span.
  Person names are covered well: 112 of 29,605 "First Last" pairs are not labelled (0.4%).
- A city or state inside a full postal address is LOCATION here, so it is not scored.
- first_name and last_name are separate spans: "Maria Bonner" is two PERSON spans.
- 34 pairs of source spans overlap (for example a user_name inside an email). They are kept.
- 4 source spans have white space at an edge; the loader trims them.
- Every MUST_MASK label has at least one source label. There is no dedicated source label for
  passport numbers, driving licence numbers, IBANs or crypto wallets. Seen examples carry
  unique_id (OTHER, so not scored), certificate_license_number or account_number.
"""

from __future__ import annotations

import ast
import random
from collections import defaultdict

import pyarrow as pa
import pyarrow.parquet as pq

from ..hub import hf_file
from ..types import Doc, Span

NAME = "nemotron"
LICENSE = "CC BY 4.0"
REPO = "nvidia/Nemotron-PII"
REVISION = "b70ffaf5ff39e079776134c5bf4381f00a9fd1ed"
FILENAME = "data/test-00000-of-00001.parquet"
SOURCE = f"https://huggingface.co/datasets/{REPO} @ {REVISION} ({FILENAME}, test split)"
LANG = "en"

LABEL_MAP = {
    "first_name": "PERSON",
    "last_name": "PERSON",
    "email": "EMAIL",
    "phone_number": "PHONE",
    "fax_number": "PHONE",
    "street_address": "ADDRESS",
    "postcode": "ADDRESS",
    "ssn": "ID_NUMBER",
    "national_id": "ID_NUMBER",
    "tax_id": "ID_NUMBER",
    "certificate_license_number": "ID_NUMBER",
    "license_plate": "ID_NUMBER",
    "vehicle_identifier": "ID_NUMBER",
    "medical_record_number": "ID_NUMBER",
    "health_plan_beneficiary_number": "ID_NUMBER",
    "biometric_identifier": "ID_NUMBER",
    "customer_id": "ID_NUMBER",
    "employee_id": "ID_NUMBER",
    "account_number": "FINANCIAL",
    "bank_routing_number": "FINANCIAL",
    "swift_bic": "FINANCIAL",
    "credit_debit_card": "FINANCIAL",
    "cvv": "FINANCIAL",
    "date_of_birth": "DATE_OF_BIRTH",
    "user_name": "USERNAME",
    "ipv4": "IP_ADDRESS",
    "ipv6": "IP_ADDRESS",
    "mac_address": "IP_ADDRESS",
    "device_identifier": "IP_ADDRESS",
    "password": "SECRET",
    "pin": "SECRET",
    "api_key": "SECRET",
    "company_name": "ORG",
    "city": "LOCATION",
    "county": "LOCATION",
    "state": "LOCATION",
    "country": "LOCATION",
    "coordinate": "LOCATION",
    "date": "DATE",
    "date_time": "DATE",
    "time": "DATE",
    "url": "URL",
    "age": "AGE",
    "http_cookie": "OTHER",
    "unique_id": "OTHER",
    "occupation": "OTHER",
    "employment_status": "OTHER",
    "education_level": "OTHER",
    "gender": "OTHER",
    "language": "OTHER",
    "blood_type": "OTHER",
    "race_ethnicity": "OTHER",
    "religious_belief": "OTHER",
    "political_view": "OTHER",
    "sexuality": "OTHER",
}


def _spans(doc_id: str, text: str, literal: str) -> tuple[list[Span], list[str]]:
    """Parse the `spans` column. Returns the spans and their source labels, in the same order."""
    found = []
    for item in ast.literal_eval(literal):
        start, end = item["start"], item["end"]
        value = text[start:end]
        if value.casefold() != str(item["text"]).casefold():
            raise ValueError(f"{doc_id}: span {start}:{end} is {value!r}, the source says {item['text']!r}")
        start += len(value) - len(value.lstrip())
        end -= len(value) - len(value.rstrip())
        found.append((Span(start, end, LABEL_MAP[item["label"]]), item["label"]))
    found.sort()
    return [span for span, _ in found], [label for _, label in found]


def _pick(uids: list[str], locales: list[str], domains: list[str], count: int, seed: int) -> list[int]:
    """Row numbers of `count` documents, taken one per domain in turn."""
    by_domain: dict[str, list[int]] = defaultdict(list)
    for _, _, domain, row in sorted(zip(uids, locales, domains, range(len(uids)), strict=True)):
        by_domain[domain].append(row)
    rng = random.Random(seed)
    groups = [by_domain[domain] for domain in sorted(by_domain)]
    rng.shuffle(groups)
    for rows in groups:
        rng.shuffle(rows)
    in_turn = sorted((rank, position, row) for position, rows in enumerate(groups) for rank, row in enumerate(rows))
    return sorted(row for _, _, row in in_turn[:count])


def build(per_lang: int, seed: int) -> list[Doc]:
    path = hf_file(REPO, REVISION, FILENAME, repo_type="dataset")
    keys = pq.read_table(path, columns=["uid", "locale", "domain"]).to_pydict()
    picked = _pick(keys["uid"], keys["locale"], keys["domain"], per_lang, seed)
    columns = ["uid", "locale", "domain", "document_type", "document_format", "text", "spans"]
    docs = []
    rows = pa.array(picked, type=pa.int64())  # typed, so that an empty selection (per_lang 0) also works
    for row in pq.read_table(path, columns=columns).take(rows).to_pylist():
        doc_id = f"{NAME}-{LANG}-{row['uid']}-{row['locale']}"
        spans, labels = _spans(doc_id, row["text"], row["spans"])
        meta = {key: row[key] for key in ("domain", "document_type", "document_format", "locale")}
        docs.append(Doc(id=doc_id, source=NAME, lang=LANG, text=row["text"], spans=spans, meta={**meta, "labels": labels}))
    return docs
