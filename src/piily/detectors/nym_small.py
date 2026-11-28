"""Wismut/nym-pii-multilingual-small (MIT): mmBERT-small student, 16 layers, 22 languages.

File used: int8/model_int8.onnx (8-bit word table, 16-bit layers, 139 MB), the build its
author recommends as near-lossless.
"""

from __future__ import annotations

from .onnx_token_classifier import OnnxTokenClassifier, TokenClassifierSpec

NAME = "nym_small"

LABEL_MAP = {
    "GIVEN_NAME": "PERSON", "SURNAME": "PERSON",
    "EMAIL": "EMAIL",
    "PHONE": "PHONE", "FAX_NUMBER": "PHONE",
    "STREET_ADDRESS": "ADDRESS", "STREET_NAME": "ADDRESS", "BUILDING_NUMBER": "ADDRESS",
    "SECONDARY_ADDRESS": "ADDRESS", "ZIP_CODE": "ADDRESS", "CITY": "ADDRESS", "STATE": "ADDRESS",
    "COUNTRY": "LOCATION",
    "GOVERNMENT_ID": "ID_NUMBER", "SSN": "ID_NUMBER", "TAX_ID": "ID_NUMBER", "PASSPORT": "ID_NUMBER",
    "DRIVERS_LICENSE": "ID_NUMBER", "LICENSE_PLATE": "ID_NUMBER", "MEDICAL_RECORD_NUMBER": "ID_NUMBER",
    "CUSTOMER_ID": "ID_NUMBER", "EMPLOYEE_ID": "ID_NUMBER",
    "CREDIT_DEBIT_CARD": "FINANCIAL", "CVV": "FINANCIAL", "IBAN": "FINANCIAL", "ACCOUNT_NUMBER": "FINANCIAL",
    "ROUTING_NUMBER": "FINANCIAL", "SWIFT_BIC": "FINANCIAL",
    "DATE_OF_BIRTH": "DATE_OF_BIRTH",
    "USERNAME": "USERNAME",
    "MAC_ADDRESS": "IP_ADDRESS",
    "PASSWORD": "SECRET", "API_KEY": "SECRET", "PIN": "SECRET",
    "COMPANY_NAME": "ORG",
    "DATE": "DATE", "TIME": "DATE",
    "URL": "URL",
    "AGE": "AGE",
    "GENDER": "OTHER",
}

SPEC = TokenClassifierSpec(
    name=NAME,
    repo="Wismut/nym-pii-multilingual-small",
    revision="4348999cd3c2e20c49615e9af7c6bbb45b64cd85",
    model_file="int8/model_int8.onnx",
    tokenizer_file="int8/tokenizer.json",
    config_file="int8/config.json",
    label_map=LABEL_MAP,
    max_tokens=1024,
    overlap_tokens=128,
)


def load(threads: int = 4) -> OnnxTokenClassifier:
    return OnnxTokenClassifier(SPEC, threads=threads)
