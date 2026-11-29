import base64
import hashlib
import ipaddress
import json
import re
from collections import Counter
from pathlib import Path

import pytest

from piily.policy import LABELS, MUST_MASK, OPTIONAL
from piily.synth import taxonomy
from piily.synth.makers import contact
from piily.synth.pools import COUNTRIES


# ---------- check-digit functions, written from the public rules (not imported from the generator) ----------

def digits(text: str) -> list[int]:
    return [int(char) for char in text if char.isdigit()]


def alnum(text: str) -> str:
    return "".join(char for char in text.upper() if char.isalnum())


def luhn(text: str) -> bool:
    total = 0
    for index, digit in enumerate(reversed(digits(text))):
        if index % 2:
            digit = digit * 2 - 9 if digit > 4 else digit * 2
        total += digit
    return total % 10 == 0


def mod97(text: str) -> int:
    return int("".join(str(int(char, 36)) for char in alnum(text))) % 97


def iban(text: str) -> bool:
    value = alnum(text)
    return mod97(value[4:] + value[:4]) == 1


DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"


def spanish_dni_nie(text: str) -> bool:
    value = alnum(text)
    body = value[:-1]
    if body[0] in "XYZ":
        body = str("XYZ".index(body[0])) + body[1:]
    elif body[0] in "KLM":
        body = body[1:]
    return DNI_LETTERS[int(body) % 23] == value[-1]


CF_ODD = dict(zip("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                  [1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 2, 4, 18, 20, 11, 3, 6, 8, 12, 14, 16, 10, 22, 25, 24, 23], strict=True))


def codice_fiscale(text: str) -> bool:
    value = alnum(text)
    total = sum(CF_ODD[char] if index % 2 == 0 else (int(char) if char.isdigit() else ord(char) - 65) for index, char in enumerate(value[:15]))
    return len(value) == 16 and chr(65 + total % 26) == value[15]


def french_nir(text: str) -> bool:
    value = alnum(text).replace("2A", "19").replace("2B", "18")
    return len(value) == 15 and 97 - int(value[:13]) % 97 == int(value[13:])


def brazilian_cpf(text: str) -> bool:
    value = digits(text)

    def check(count: int) -> int:
        rest = sum(digit * weight for digit, weight in zip(value[:count], range(count + 1, 1, -1), strict=True)) % 11
        return 0 if rest < 2 else 11 - rest

    return len(value) == 11 and len(set(value)) > 1 and check(9) == value[9] and check(10) == value[10]


def german_steuer_id(text: str) -> bool:
    value = digits(text)
    if len(value) != 11 or value[0] == 0:
        return False
    counts = sorted((value[:10].count(digit) for digit in set(value[:10])), reverse=True)
    if counts[0] not in (2, 3) or any(count > 1 for count in counts[1:]):
        return False
    product = 10
    for digit in value[:10]:
        total = (digit + product) % 10 or 10
        product = (2 * total) % 11
    return (11 - product) % 10 == value[10]


def portuguese_nif(text: str) -> bool:
    value = digits(text)
    rest = sum(digit * weight for digit, weight in zip(value[:8], range(9, 1, -1), strict=True)) % 11
    return len(value) == 9 and (0 if rest < 2 else 11 - rest) == value[8]


VIN_VALUES = dict(zip("ABCDEFGHJKLMNPRSTUVWXYZ", [1, 2, 3, 4, 5, 6, 7, 8, 1, 2, 3, 4, 5, 7, 9, 2, 3, 4, 5, 6, 7, 8, 9], strict=True))


def vin(text: str) -> bool:
    value = alnum(text)
    total = sum((int(char) if char.isdigit() else VIN_VALUES[char]) * weight
                for char, weight in zip(value, [8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2], strict=True))
    return "0123456789X"[total % 11] == value[8]


def ean13(text: str) -> bool:
    value = digits(text)
    return len(value) == 13 and (10 - sum(digit * (3 if index % 2 else 1) for index, digit in enumerate(value[:12])) % 10) % 10 == value[12]


def nhs_number(text: str) -> bool:
    value = digits(text)
    check = 11 - sum(digit * weight for digit, weight in zip(value[:9], range(10, 1, -1), strict=True)) % 11
    return len(value) == 10 and check != 10 and check % 11 == value[9]


def mrz_digit(field: str) -> str:
    return str(sum((0 if char == "<" else int(char, 36)) * weight for char, weight in zip(field, [7, 3, 1] * 30, strict=False)) % 10)


def weighted(value: list[int], weights: list[int]) -> int:
    return sum(digit * weight for digit, weight in zip(value, weights, strict=True))


def irish_ppsn(text: str) -> bool:
    value = alnum(text).removeprefix("IE")
    second = "WABCDEFGHI".index(value[8]) if len(value) == 9 else 0
    return "WABCDEFGHIJKLMNOPQRSTUV"[(weighted(digits(value[:7]), [8, 7, 6, 5, 4, 3, 2]) + 9 * second) % 23] == value[7]


def belgian_national_number(text: str) -> bool:
    value = "".join(map(str, digits(text)))
    return int(value[9:]) in (97 - int(value[:9]) % 97, 97 - int("2" + value[:9]) % 97)


def aba_routing(text: str) -> bool:
    value = digits(text)[:9]
    return (3 * (value[0] + value[3] + value[6]) + 7 * (value[1] + value[4] + value[7]) + value[2] + value[5] + value[8]) % 10 == 0


def mexican_clabe(text: str) -> bool:
    value = digits(text)
    return len(value) == 18 and (10 - sum(digit * weight % 10 for digit, weight in zip(value[:17], [3, 7, 1] * 6, strict=False)) % 10) % 10 == value[17]


def argentine_cuit(text: str) -> bool:
    value = digits(text)
    check = 11 - weighted(value[:10], [5, 4, 3, 2, 7, 6, 5, 4, 3, 2]) % 11
    return len(value) == 11 and (0 if check == 11 else check) == value[10]


def colombian_nit(text: str) -> bool:
    value = digits(text)
    rest = sum(digit * weight for digit, weight in zip(reversed(value[:-1]), [3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71], strict=False)) % 11
    return (rest if rest < 2 else 11 - rest) == value[-1]


def brazilian_cnpj(text: str) -> bool:
    value = [ord(char) - 48 for char in alnum(text)]

    def check(count: int) -> int:
        rest = weighted(value[:count], ([5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2] if count == 12 else [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])) % 11
        return 0 if rest < 2 else 11 - rest

    return len(value) == 14 and check(12) == value[12] and check(13) == value[13]


def orcid(text: str) -> bool:
    value = alnum(text.rsplit("/", 1)[-1])
    total = 0
    for char in value[:15]:
        total = (total + int(char)) * 2
    return "0123456789X"[(12 - total % 11) % 11] == value[15]


def base58check(text: str) -> bool:
    number = 0
    for char in text:
        number = number * 58 + "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz".index(char)
    raw = number.to_bytes((number.bit_length() + 7) // 8, "big")
    raw = b"\x00" * (len(text) - len(text.lstrip("1"))) + raw
    return hashlib.sha256(hashlib.sha256(raw[:-4]).digest()).digest()[:4] == raw[-4:]


def german_pzn(text: str) -> bool:
    value = digits(text)
    return len(value) == 8 and sum(digit * index for index, digit in enumerate(value[:7], 1)) % 11 == value[7]


def swiss_uid(text: str) -> bool:
    value = digits(text)
    return (11 - weighted(value[:8], [5, 4, 3, 2, 7, 6, 5, 4]) % 11) % 11 == value[8]


def upu_s10(text: str) -> bool:
    value = digits(text)
    check = 11 - weighted(value[:8], [8, 6, 4, 2, 3, 5, 9, 7]) % 11
    return {10: 0, 11: 5}.get(check, check) == value[8]


# The ELSTER 11er procedure: state -> (prefix of the 13-digit federal form, factors of its first 12 digits).
STEUERNUMMER_STATES = {
    "Berlin": ("11", [0, 0, 2, 9, 0, 8, 7, 6, 5, 4, 3, 2]),  # procedure B: tax office 13, districts 201-693
    "Bavaria": ("9", [0, 5, 4, 3, 0, 2, 7, 6, 5, 4, 3, 2]),
    "NRW": ("5", [0, 3, 2, 1, 0, 7, 6, 5, 4, 3, 2, 1]),
}


def german_steuernummer(description: str, example: str) -> bool:
    state = description.split()[0]
    prefix, factors = STEUERNUMMER_STATES[state]
    office, district, number = example.split("/")
    value = digits(prefix + office + "0" + district + number)
    rest = weighted(value[:12], factors) % 11
    return len(value) == 13 and (rest if state == "NRW" else (11 - rest) % 11) == value[12]  # a check of 10 is never issued


def brazilian_rg_sao_paulo(text: str) -> bool:
    value = alnum(text)[:9]
    check = 11 - weighted(digits(value[:8]), [2, 3, 4, 5, 6, 7, 8, 9]) % 11
    return {10: "X", 11: "0"}.get(check, str(check)) == value[8]


def portuguese_niss(text: str) -> bool:
    value = digits(text)
    return len(value) == 11 and 9 - weighted(value[:10], [29, 23, 19, 17, 13, 11, 7, 5, 3, 2]) % 10 == value[10]


def german_driving_licence(text: str) -> bool:
    total = sum(int(char, 36) * weight for char, weight in zip(text[:9], range(9, 0, -1), strict=True))
    return len(text) == 11 and "0123456789X"[total % 11] == text[9]


def brazilian_cns(text: str) -> bool:
    value = digits(text)
    shape = len(value) == 15 and (value[0] in (7, 8, 9) or (value[0] in (1, 2) and value[11:14] in ([0, 0, 0], [0, 0, 1])))
    return shape and weighted(value, list(range(15, 0, -1))) % 11 == 0


def portuguese_utente(text: str) -> bool:
    value = digits(text)
    product = 0
    for digit in value[:8]:  # ISO 7064 MOD 11-2
        product = (product + digit) * 2 % 11
    return len(value) == 9 and (12 - product) % 11 == value[8]


def australian_provider_number(text: str) -> bool:
    total = weighted(digits(text[:6]), [3, 5, 8, 4, 2, 1]) + "0123456789ABCDEFGHJKLMNPQRTUVWXY".index(text[6]) * 6
    return len(text) == 8 and "YXWTLKJHFBA"[total % 11] == text[7]


def belgian_inami(text: str) -> bool:
    value = alnum(text)
    return len(value) == 11 and int(value[6:8]) == 97 - int(value[:6]) % 97


def swiss_zsr(text: str) -> bool:
    value = alnum(text)
    rest = weighted(digits(value), [6, 5, 4, 3, 2, 1]) % 26
    return len(value) == 7 and rest > 0 and chr(ord("A") + rest - 1) == value[0]


def british_uln(text: str) -> bool:
    value = digits(text)
    rest = weighted(value[:9], [10, 9, 8, 7, 6, 5, 4, 3, 2]) % 11
    return len(value) == 10 and value[0] != 0 and rest != 0 and 10 - rest == value[9]


def gs1(text: str) -> bool:
    """The check digit of a GS1 key of any length: weights 3,1 from the right on the digits before it."""
    value = digits(text)
    return (10 - sum(digit * (1 if index % 2 else 3) for index, digit in enumerate(reversed(value[:-1]))) % 10) % 10 == value[-1]


def spanish_cups(text: str) -> bool:
    value = alnum(text)
    rest = int(value[2:18]) % 529
    return value[18:20] == DNI_LETTERS[rest // 23] + DNI_LETTERS[rest % 23]


def german_malo(text: str) -> bool:
    value = digits(text)
    return len(value) == 11 and value[0] != 0 and (10 - (sum(value[0:10:2]) + 2 * sum(value[1:10:2])) % 10) % 10 == value[10]


def spanish_catastro(text: str) -> bool:
    value = alnum(text)

    def letter(part: str) -> str:
        values = [int(char) if char.isdigit() else "ABCDEFGHIJKLMNÑOPQRSTUVWXYZ".index(char) + 1 for char in part]
        return "MQWERTYUIOPASDFGHJKLBZX"[weighted(values, [13, 15, 12, 5, 4, 17, 9, 21, 3, 7, 1]) % 23]

    return len(value) == 20 and letter(value[:7] + value[14:18]) + letter(value[7:14] + value[14:18]) == value[18:]


def swiss_egrid(text: str) -> bool:
    return re.fullmatch(r"CH\d{12}", text) is not None and 97 - int(text[2:12]) % 97 == int(text[12:])


def australian_nmi(text: str) -> bool:
    values = "".join(str(ord(char) * (2 - index % 2)) for index, char in enumerate(reversed(text[:10])))  # the rightmost character is doubled
    return len(text) == 11 and (10 - sum(digits(values)) % 10) % 10 == int(text[10])


def brazilian_cnj(text: str) -> bool:
    value = "".join(map(str, digits(text)))
    return len(value) == 20 and int(value[:7] + value[9:] + value[7:9]) % 97 == 1


def austrian_uid(text: str) -> bool:
    value = digits(text)
    return len(value) == 8 and (6 - sum(sum(divmod(2 * digit, 10)) if index % 2 else digit for index, digit in enumerate(value[:7]))) % 10 == value[7]


RIO_ORDER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789+"


def french_rio(text: str, phone: str) -> bool:
    """The 3 key characters of a RIO: three running sums over the first 9 characters and the 10 digits of the phone number."""
    sums = [0, 0, 0]
    for char in text[:9] + "".join(map(str, digits(phone))):
        sums = [(factor * total + RIO_ORDER.index(char)) % 37 for factor, total in zip([1, 2, 4], sums, strict=True)]
    return len(text) == 12 and "".join(RIO_ORDER[total] for total in sums) == text[9:]


def esim_eid(text: str) -> bool:
    return len(text) == 32 and int(text) % 97 == 1


def mod10_recursive(text: str) -> bool:
    value = digits(text)
    carry = 0
    for digit in value[:-1]:
        carry = [0, 9, 4, 6, 8, 2, 7, 1, 3, 5][(carry + digit) % 10]
    return (10 - carry) % 10 == value[-1]


def ups_tracking(text: str) -> bool:
    if not re.fullmatch(r"1Z[0-9A-Z]{15}\d", text):
        return False
    value = [int(char) if char.isdigit() else (ord(char) - 63) % 10 for char in text[2:17]]
    return (10 - (sum(value[0::2]) + 2 * sum(value[1::2])) % 10) % 10 == int(text[17])


def brazilian_boleto(text: str) -> bool:
    """The digit line of a boleto: fields 1-3 end in a mod 10 digit (the Luhn sum), field 4 is the mod 11 digit of the 43 other barcode digits."""
    fields = [field.replace(".", "") for field in text.split()]
    barcode = fields[0][:4] + fields[4] + fields[0][4:9] + fields[1][:10] + fields[2][:10]
    general = 11 - sum(int(digit) * (2 + index % 8) for index, digit in enumerate(reversed(barcode))) % 11
    return len(barcode) == 43 and all(luhn(field) for field in fields[:3]) and str(1 if general in (0, 10, 11) else general) == fields[3]


# The first word of a card format -> pattern of the first digits (check_rule of payment_card_number; the Elo ranges that hold "in parts" are left out).
CARD_PREFIXES = {
    "Visa": "4", "Mastercard": "5[1-5]|222[1-9]|22[3-9]|2[3-6]|27[01]|2720", "Amex": "3[47]", "Discover": "6011|64[4-9]|65",
    "Maestro": "5018|5020|5038|5893|6304|6759|676[123]", "JCB": "35(2[89]|[3-8])", "UnionPay": "62",
    "Elo": "63629[78]|636368|627780|65165[2-9]|6516[6-9]|65170[0-4]|6550[0-4]|65505[0-7]",
    "Hipercard": "606282|3841[046]0|637095|637568|637599|637609|637612",
    "Carnet": "506199|506[2-4]|286900|502275|606333|627535|636318|636379|639388|639484|639559|588772",
}


# Item 5 of the final step: the scheme code of a form of payment in a reservation -> the card scheme and the length of its number.
FOP_SCHEMES = {"VI": ("Visa", 16), "CA": ("Mastercard", 16), "AX": ("Amex", 15)}


def payment_card(description: str, example: str) -> bool:
    if description == "form of payment of a reservation":  # CC + scheme code + number + / + MMYY: the code fits the number
        found = re.fullmatch(r"CC([A-Z]{2})(\d+)/(0[1-9]|1[0-2])\d\d", example)
        if found is None or found.group(1) not in FOP_SCHEMES:
            return False
        scheme, length = FOP_SCHEMES[found.group(1)]
        number = found.group(2)
        return luhn(number) and len(number) == length and re.match(CARD_PREFIXES[scheme], number) is not None
    prefix = CARD_PREFIXES.get(re.split(r"\W", description)[0])
    return luhn(example) and (prefix is None or re.match(prefix, alnum(example)) is not None)


def structured_reference(description: str, example: str) -> bool | None:
    if description.startswith("ISO 11649"):
        return iban(example)
    if description.startswith("BE"):
        return int(alnum(example)[10:]) == (int(alnum(example)[:10]) % 97 or 97)
    if description.startswith("CH"):
        return mod10_recursive(example)
    return brazilian_boleto(example) if "boleto" in description else None


def mrz_td3(example: str) -> bool:
    line = example.split(" / ")[1]
    return (len(line) == 44 and mrz_digit(line[0:9]) == line[9] and mrz_digit(line[13:19]) == line[19] and mrz_digit(line[21:27]) == line[27]
            and mrz_digit(line[28:42]) == line[42] and mrz_digit(line[0:10] + line[13:20] + line[21:43]) == line[43])


def mrz_td1(example: str) -> bool:
    first, second, third = example.split(" / ")
    return (len(first) == len(second) == len(third) == 30 and mrz_digit(first[5:14]) == first[14] and mrz_digit(second[0:6]) == second[6]
            and mrz_digit(second[8:14]) == second[14] and mrz_digit(first[5:30] + second[0:7] + second[8:15] + second[18:29]) == second[29])


def mrz_2x36(description: str, example: str) -> bool:
    first, second = example.split(" / ")
    if len(first) != 36 or len(second) != 36:
        return False
    if description.startswith("FR identity card"):  # the office code of line 1 stands again in line 2
        return (first[30:33] == second[4:7] and mrz_digit(second[0:12]) == second[12] and mrz_digit(second[27:33]) == second[33]
                and mrz_digit(first + second[:35]) == second[35])
    fields = mrz_digit(second[0:9]) == second[9] and mrz_digit(second[13:19]) == second[19] and mrz_digit(second[21:27]) == second[27]
    return fields and (description.startswith("visa") or mrz_digit(second[0:10] + second[13:20] + second[21:35]) == second[35])


def when(pattern: str, check):
    """Apply `check` only to the examples whose cleaned form matches `pattern`."""
    return lambda description, example: check(example) if re.fullmatch(pattern, alnum(example)) else None


def where(word: str, check):
    """Apply `check` only to the formats whose description holds `word`."""
    return lambda description, example: check(example) if word in description else None


def always(check):
    return lambda description, example: check(example)


IBAN = when(r"(GB|IE|FR|BE|CH|ES|DE|AT|IT|PT|BR|NL|LU)\d{2}[A-Z0-9]{11,30}", iban)
# entity type id -> function(description, example) that gives True, False, or None when the rule does not cover this format
CHECKS = {
    # Luhn
    "payment_card_number": payment_card, "card_track_data": always(lambda example: luhn(re.search(r"\d{16}", example).group())),
    "ca_sin": always(luhn), "imei": when(r"\d{15}", luhn), "iccid": always(luhn), "au_ihi": always(luhn), "au_hpi_i": always(luhn),
    "us_npi": always(lambda example: luhn("80840" + example)), "fr_rpps_adeli": always(luhn), "it_partita_iva": where("partita IVA", luhn),
    "ca_bn_neq": where("BN", lambda example: luhn(example.replace(" ", "")[:9])), "mx_nss": always(luhn), "ca_health_card_number": where("Ontario", luhn),
    "fr_siren_siret_tva": lambda description, example: luhn(example) if description.startswith(("SIREN", "SIRET", "RCS")) else (
        int(alnum(example)[2:4]) == (12 + 3 * (int(alnum(example)[4:]) % 97)) % 97),
    # IBAN and other ISO 7064 mod 97-10 schemes
    **{f"bank_account_{country}": IBAN for country in ["gb", "ie", "fr", "be", "es", "de", "at", "it", "pt", "br"]},
    "bank_account_ch": lambda description, example: mod10_recursive(example) if "PostFinance" in description else IBAN(description, example),
    "iban_other_country": IBAN, "lei": always(lambda example: mod97(example) == 1), "payment_reference_structured": structured_reference,
    "br_cnj_case_number": always(brazilian_cnj), "esim_eid": always(esim_eid),
    "sepa_creditor_identifier": always(lambda example: 98 - mod97(example[7:] + example[:2] + "00") == int(example[2:4])),
    # national numbers
    "es_dni": lambda description, example: None if "IDESP" in description else spanish_dni_nie(example),
    "es_nie": always(spanish_dni_nie), "it_codice_fiscale": always(codice_fiscale), "fr_nir": always(french_nir), "br_cpf": always(brazilian_cpf),
    "de_steuer_id": always(german_steuer_id), "pt_nif": always(portuguese_nif), "pt_nipc": always(portuguese_nif),
    "ch_ahv": where("13 digits", ean13), "gb_nhs_number": always(nhs_number), "gb_chi_number": always(nhs_number), "gb_hc_number": always(nhs_number),
    "ie_ppsn": always(irish_ppsn), "ie_cro_and_vat_number": where("VAT", irish_ppsn), "be_national_register_number": always(belgian_national_number),
    "be_eid_card_number": always(lambda example: int(alnum(example)[10:]) == (int(alnum(example)[:10]) % 97 or 97)),
    "be_bce_number": always(lambda example: int(alnum(example)[-2:]) == 97 - int(alnum(example)[-10:-2]) % 97),
    "au_tfn": always(lambda example: weighted(digits(example), [1, 4, 3, 7, 5, 8, 6, 9, 10]) % 11 == 0),
    "au_abn_acn": lambda description, example: (
        weighted([digits(example)[0] - 1] + digits(example)[1:], [10, 1, 3, 5, 7, 9, 11, 13, 15, 17, 19]) % 89 == 0 if description.startswith("ABN")
        else (10 - weighted(digits(example)[:8], [8, 7, 6, 5, 4, 3, 2, 1]) % 10) % 10 == digits(example)[8]),
    "gb_utr": always(lambda example: "21987654321"[weighted(digits(example)[1:10], [6, 7, 8, 9, 10, 5, 4, 3, 2]) % 11] == str(digits(example)[0])),
    "ar_cuil_cuit": always(argentine_cuit), "ar_cuit_company": always(argentine_cuit), "co_nit_person": always(colombian_nit),
    "co_nit_company": always(colombian_nit), "br_cnpj": always(brazilian_cnpj), "ch_uid": always(swiss_uid),
    "br_pis_nis": always(lambda example: (11 - weighted(digits(example)[:10], [3, 2, 9, 8, 7, 6, 5, 4, 3, 2]) % 11) % 11 % 10 == digits(example)[10]),
    "mx_curp": always(lambda example: (10 - sum("0123456789ABCDEFGHIJKLMNÑOPQRSTUVWXYZ".index(char) * (18 - index) for index, char in enumerate(example[:17])) % 10) % 10
                      == int(example[17])),
    "us_dea_number": always(lambda example: (sum(digits(example)[0:6:2]) + 2 * sum(digits(example)[1:6:2])) % 10 == digits(example)[6]),
    "orcid_id": always(orcid),
    "treatment_code": lambda description, example: german_pzn(example) if "PZN" in description else (ean13(example) if "CIP13" in description else None),
    "tracking_number": lambda description, example: upu_s10(example) if "S10" in description else (ups_tracking(example) if description.startswith("UPS") else None),
    "at_company_numbers": where("UID", austrian_uid),
    "sim_or_porting_code": lambda description, example: french_rio(example, description.partition("the number ")[2]) if "RIO" in description else None,
    "de_steuernummer": german_steuernummer, "br_rg": always(brazilian_rg_sao_paulo), "pt_niss": always(portuguese_niss),
    "at_bpk": always(lambda example: len(base64.b64decode(example, validate=True)) == 20),
    # health, professional and learner numbers
    "br_cns": always(brazilian_cns), "pt_utente_sns": always(portuguese_utente), "au_ahpra": where("provider", australian_provider_number),
    "be_inami_riziv": always(belgian_inami), "ch_zsr_number": always(swiss_zsr), "gb_upn_uln": where("ULN", british_uln),
    # supply points and land registers
    "be_ean_supply_point": always(gs1), "es_cups": always(spanish_cups), "de_malo_zaehlpunkt": where("MaLo", german_malo),
    "au_nmi": where("checksum", australian_nmi),
    "land_register_reference": lambda description, example: (
        spanish_catastro(example) if "catastral" in description else (swiss_egrid(example) if "E-GRID" in description else None)),
    # documents and vehicles
    "vin": where("North American", vin), "mrz_passport_td3": always(mrz_td3), "mrz_id_card_td1": always(mrz_td1), "mrz_td2_or_visa": mrz_2x36,
    "de_personalausweis_number": where("check digit", lambda example: mrz_digit(example[:9]) == example[9]),
    "passport_de": where("check digit", lambda example: mrz_digit(example[:9]) == example[9]),
    "driving_licence_de": always(german_driving_licence),
    # bank codes
    "us_aba_routing_number": always(aba_routing), "bank_account_us": where("routing", aba_routing), "cheque_code_line": where("US", aba_routing),
    "bank_account_mx": always(mexican_clabe),
    # wallets and keys
    "btc_address": lambda description, example: None if "bech32" in description else base58check(example),
    "crypto_extended_public_key": always(base58check), "wallet_private_key": where("WIF", base58check),
    "disk_recovery_key": where("BitLocker", lambda example: all(int(group) % 11 == 0 and int(group) < 720896 for group in example.split("-"))),
    "driving_licence_es": always(spanish_dni_nie),
    "cl_rut": always(lambda example: "0123456789K"[-weighted(digits(example[:-1])[::-1], [2, 3, 4, 5, 6, 7, 2, 3][:len(digits(example[:-1]))]) % 11] == example[-1]),
    "ec_cedula": always(lambda example: -sum(sum(divmod(digit * weight, 10)) for digit, weight in zip(digits(example)[:9], [2, 1] * 5)) % 10 == digits(example)[9]),
    "uy_ci": always(lambda example: -weighted(digits(example)[:7], [2, 9, 8, 7, 6, 3, 4]) % 10 == digits(example)[7]),
    "nl_bsn": always(lambda example: weighted(digits(example), [9, 8, 7, 6, 5, 4, 3, 2, -1]) % 11 == 0),
    "pl_pesel": always(lambda example: -weighted(digits(example)[:10], [1, 3, 7, 9, 1, 3, 7, 9, 1, 3]) % 10 == digits(example)[10]),
    # LOINC: the digit after the hyphen is the Mod 10 (Luhn) check digit; the rsID: rs + 3 to 9 digits; a UDI: the GS1 digit of its GTIN, and a serial part
    "lab_or_billing_code": where("LOINC", lambda example: luhn(example.rpartition(" ")[2])),
    "genotype_or_rsid": where("rsID", lambda example: re.search(r"\brs[1-9]\d{2,8}(?: [ACGT]/[ACGT]|\([ACGT];[ACGT]\))$", example) is not None),
    "medical_device_serial_or_udi": where("GS1", lambda example: gs1(example[4:18]) and "(21)" in example),
    "account_or_user_id_uuid": where("UUID", lambda example: re.search(r"(?<![0-9a-f-])[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}(?![0-9a-f-])", example) is not None),
    # the id of a patient record as a UUID of version 4; a DICOM UID of the root 2.25 (one number below 2 ** 128 without a zero in front); a
    # certificate identifier (URN:UVCI, version 01, the state, capital letters and digits with '/', and in print '#' with one check character
    # whose rule no source gives: shape only; Germany writes "URN:UVCI:01DE/", the other states "URN:UVCI:01:" + state + ":"); the NIR and
    # the NSS of the two planned types
    "fhir_patient_reference_id": where("UUID", lambda example: re.search(r"(?<![0-9a-f-])[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}(?![0-9a-f-])", example) is not None),
    "imaging_study_identifier": where("DICOM", lambda example: (found := re.search(r"(?<![\d.])2\.25\.([1-9]\d{0,38})(?![\d.])", example)) is not None and int(found.group(1)) < 2 ** 128),
    "vaccination_certificate_identifier": always(
        lambda example: re.fullmatch(r"URN:UVCI:01(:(?!DE)[A-Z]{2}:|DE/)[A-Z0-9]+(/[A-Z0-9]+)*(#[A-Z0-9])?", example) is not None),
    "fr_carte_vitale_or_ins_number": always(french_nir), "mx_imss_issste_affiliate_number": always(luhn),
    # a citation: the year of the ECLI code is the year of the date of the decision
    "case_citation": always(lambda example: re.search(r"(?:19|20)\d\d", example).group()
                            == re.search(r"(?:EU:[CT]|ECLI:[A-Z]{2}:[A-Z]+):((?:19|20)\d\d):", example).group(1)),
}


def example_of(form: str) -> tuple[str, str]:
    """Description and example of a format, as the check functions take them."""
    return taxonomy.description_of(form), taxonomy.example_of(form)


@pytest.mark.parametrize("entity_id", sorted(CHECKS))
def test_examples_pass_their_check_rule(entity_id):
    entity_type = taxonomy.ENTITY[entity_id]
    assert entity_type.check_rule, entity_id
    results = {form: CHECKS[entity_id](*example_of(form)) for form in entity_type.formats}
    assert not [form for form, result in results.items() if result is False]
    assert any(result is True for result in results.values()), f"{entity_id}: no format was checked"


def test_the_required_check_rules_are_covered():
    used = {entity_id for entity_id, check in CHECKS.items() if any(check(*example_of(form)) for form in taxonomy.ENTITY[entity_id].formats)}
    for entity_id in ["payment_card_number", "iban_other_country", "es_dni", "es_nie", "it_codice_fiscale", "fr_nir", "br_cpf", "de_steuer_id", "pt_nif", "vin",
                      "ch_ahv"]:  # Luhn, IBAN, DNI/NIE, codice fiscale, NIR, CPF, Steuer-ID, NIF, VIN, EAN-13
        assert entity_id in used


def test_the_business_number_check_takes_every_written_form():
    check = CHECKS["ca_bn_neq"]
    for written in ["441905932 RT0001", "441905932RT0001", "441 905 932 RT 0001", "441905932"]:
        assert check("BN + program account", written), written
    assert not check("BN + program account", "441905933RT0001")


def test_check_functions_reject_wrong_values():
    assert not luhn("4200 2977 2769 3106") and not iban("GB03 BARC 2687 3319 6327 80") and not spanish_dni_nie("28730480G")
    assert not codice_fiscale("BLLGVR87C54F205N") and not french_nir("2 63 06 69 521 317 52") and not brazilian_cpf("745.951.422-51")
    assert not german_steuer_id("12 576 435 507") and not portuguese_nif("145584748") and not vin("1G9MACJ69SL769310") and not ean13("7563606305077")
    assert not german_steuernummer("Berlin 2/3/5", "13/482/91756") and not german_steuernummer("Bavaria 3/3/5", "143/482/91756")
    assert not german_steuernummer("NRW 3/4/4", "133/5482/9175") and not brazilian_rg_sao_paulo("28.482.917-X") and not portuguese_niss("15709927799")
    assert german_driving_licence("B072RRE2I55") and not german_driving_licence("B072RRE2I65")  # the public sample of the Kraftfahrt-Bundesamt
    # the samples of the ELSTER document, written in the state form
    assert german_steuernummer("Bavaria 3/3/5", "198/815/08152") and german_steuernummer("NRW 3/4/4", "400/8150/8159")
    # the examples that the web check of the health and professional numbers found wrong
    assert not luhn("754829175") and not belgian_inami("1-48291-75-004") and not swiss_zsr("A482917") and not british_uln("4829175603")
    assert not brazilian_cns("803 4709 7831 5432") and not brazilian_cns("148 2917 5603 0021")  # a wrong sum; a right sum without 000 or 001
    assert not portuguese_utente("248291756") and not australian_provider_number("2426591B")
    assert british_uln("9276308686") and luhn("10000668540") and luhn("758035885")  # the published samples of HESA (ULN) and of the ANS (RPPS, ADELI)
    # the examples that the web check of the property, case and tech formats found wrong
    assert not gs1("541448291756038429") and not australian_nmi("63054829174") and not esim_eid("89049032004829175603842917560384")
    assert not mod10_recursive("85-482917-5") and not ean13("3400930000000") and not french_rio("02P4K7W2Q9XB", "06 39 98 12 34")
    assert not ups_tracking("1Z4K7W2Q0348291754") and not brazilian_boleto("23793.38128 60047.291756 03842.917563 5 10240000015075")
    assert not spanish_cups("ES0031266166304940FE") and not spanish_catastro("9872023 VH5797S 0001 WY") and not swiss_egrid("CH767982496079")
    assert not german_malo("58991433013") and not brazilian_cnj("3679160-63.2023.8.26.0100") and not austrian_uid("ATU37749764")
    assert not payment_card("Maestro", "5298 0274 0859 4110") and not payment_card("Elo (BR)", "5067 2175 7491 1863")  # a prefix of another scheme
    # the published samples: BDEW (MaLo), the Swiss land register (E-GRID), AEMO (NMI), a chip maker (EID), a carrier, a boleto line
    assert german_malo("41373559241") and swiss_egrid("CH787701897777") and australian_nmi("1234C6789A3") and esim_eid("89034011560010000000000000000121")
    assert ups_tracking("1Z999AA10123456784") and brazilian_boleto("00190.50095 40144.816069 06809.350314 3 37370000000100")


def test_the_check_of_a_certificate_identifier_takes_the_german_way_of_writing():
    """Fix round before gate G4 (backlog of package ids-2). Germany writes "URN:UVCI:01DE/": no ':' after the version and a '/' after the
    state. The two German samples are those of the test data of the eHealth Network (dgc-testdata, DE/2DCode/raw/1.json and 3.json),
    which the maker of package ids-2 follows (government.GERMAN_UVCI_PARTS). The check refused 1,000 of 1,000 German draws before."""
    check = CHECKS["vaccination_certificate_identifier"]
    for written in ("URN:UVCI:01DE/IZ12345A/5CWLU12RNOB9RXSEOP6FG8#W", "URN:UVCI:01DE/5CWLU12RNOB9RXSEOP6FG8#W", "URN:UVCI:01:FR:T5DWTJYS4ZR8",
                    "URN:UVCI:01:AT:10807843F94AEE0EE5093FBC254BD813#B", "URN:UVCI:01:IT:ABC1/5CWLU12RNOB9RXSEOP6FG8"):
        assert check("", written), written
    # the form of the other states with the German code, the German form with another code, another version, a ':' after the German
    # state, small letters, a check of two characters
    for written in ("URN:UVCI:01:DE:5CWLU12RNOB9RXSEOP6FG8#W", "URN:UVCI:01FR/T5DWTJYS4ZR8", "URN:UVCI:02DE/5CWLU12RNOB9RXSEOP6FG8#W",
                    "URN:UVCI:01DE:5CWLU12RNOB9RXSEOP6FG8#W", "urn:uvci:01de/5cwlu12rnob9rxseop6fg8#w", "URN:UVCI:01DE/5CWLU12RNOB9RXSEOP6FG8#WW"):
        assert not check("", written), written


# ---------- structure ----------

def test_constants_agree_with_the_project():
    assert set(taxonomy.LEGACY_LABELS) == LABELS
    assert set(taxonomy.LEGACY_MUST_MASK) == MUST_MASK
    assert set(taxonomy.COUNTRY_KEYS) == set(COUNTRIES)
    for language, countries in taxonomy.LANGUAGE_COUNTRIES.items():
        assert set(countries) == {key for key, value in COUNTRIES.items() if value[0] == language}


V2_BUILD = Path(__file__).parents[1] / "results/logs/v2_build"
# Answer A1 of the lead (2026-11-26): the default policy is the direct tier plus COMPANY_ID. The table of the architect was made before it.
MASKED_SINCE_A1 = {"BANK_ROUTING_CODE", "COMPANY_ID"}


def test_sizes_reach_the_targets():
    table = json.loads((V2_BUILD / "architect/v2_classes.json").read_text())["classes"]
    assert len(taxonomy.CLASSES) == 70 and [label_class.name for label_class in taxonomy.CLASSES] == [row["class"] for row in table]
    for row in table:
        label_class = taxonomy.CLASS[row["class"]]
        assert (label_class.tier, label_class.legacy_label, label_class.completion, label_class.group) == (
            row["tier"], row["legacy_label"], row["completion"], row["group"]), row["class"]
        assert taxonomy.masked_by_default(row["class"]) == (row["masked_by_default"] or row["class"] in MASKED_SINCE_A1), row["class"]
        assert taxonomy.family(row["class"]) == row["v1_parent"], row["class"]
    assert len(taxonomy.ENTITY_TYPES) >= 200
    assert len(taxonomy.DOMAINS) >= 40
    assert len(taxonomy.DOCUMENT_TYPES) >= 450


def test_keys_are_unique():
    for items, key in [(taxonomy.CLASSES, "name"), (taxonomy.ENTITY_TYPES, "id"), (taxonomy.DOMAINS, "key"), (taxonomy.DOCUMENT_TYPES, "id"),
                       (taxonomy.VARIATIONS, "id")]:
        repeated = [value for value, count in Counter(getattr(item, key) for item in items).items() if count > 1]
        assert not repeated, repeated


def test_classes_are_complete():
    used = {entity_type.label_class for entity_type in taxonomy.ENTITY_TYPES}
    for label_class in taxonomy.CLASSES:
        assert label_class.tier in taxonomy.TIERS
        assert label_class.legacy_label in LABELS
        assert label_class.completion in taxonomy.COMPLETIONS
        assert label_class.group in taxonomy.GROUPS
        assert label_class.definition and label_class.boundary
        assert label_class.name in used, f"{label_class.name} has no entity type"
    assert {label_class.legacy_label for label_class in taxonomy.CLASSES} == LABELS
    assert {label_class.group for label_class in taxonomy.CLASSES} == set(taxonomy.GROUPS)
    assert all(taxonomy.CLASS[name].legacy_label == name for name in LABELS & set(taxonomy.CLASS))  # one to_legacy() works on old and new labels


def test_tiers_agree_with_the_legacy_policy():
    for label_class in taxonomy.CLASSES:
        if label_class.legacy_label in MUST_MASK:
            assert label_class.tier == "direct", label_class.name
        if label_class.tier == "sensitive":  # one exception: every medical code of a document is on the sheet
            assert label_class.legacy_label in OPTIONAL and label_class.completion == ("closed" if label_class.name == "MEDICAL_CODE" else "annotated"), label_class.name
        if label_class.tier == "direct":  # one exception: the writer may add a birth place, and the annotator pass labels it
            assert label_class.completion == ("annotated" if label_class.name == "PLACE_OF_BIRTH" else "closed"), label_class.name
    # direct classes with an optional legacy label: the old test sets do not score them
    assert {label_class.name for label_class in taxonomy.CLASSES if label_class.tier == "direct" and label_class.legacy_label in OPTIONAL} == {
        "CARD_EXPIRY", "PROFILE_URL", "GEO_COORDINATES", "ONLINE_ID", "PROPERTY_ID", "PLACE_OF_BIRTH", "TRAVEL_BOOKING_REFERENCE"}
    # the product default (answer A1 of the lead): every direct class, and COMPANY_ID
    assert set(taxonomy.ALSO_MASKED_BY_DEFAULT) == {"COMPANY_ID"} and taxonomy.CLASS["COMPANY_ID"].tier == "context"
    masked = {label_class.name for label_class in taxonomy.CLASSES if taxonomy.masked_by_default(label_class.name)}
    assert masked == {label_class.name for label_class in taxonomy.CLASSES if label_class.tier == "direct"} | {"COMPANY_ID"} and len(masked) == 38
    assert taxonomy.masked_by_default("POSTAL_CODE") and taxonomy.masked_by_default("BANK_ROUTING_CODE") and not taxonomy.masked_by_default("ORGANIZATION")
    assert not any(taxonomy.masked_by_default(name) for name in taxonomy.HEALTH_CLASSES)


# ---------- label space v2 (build round 5) ----------

# The class of label space v1 that was split -> its legacy label in the frozen v1 table of policy.py.
V1_LEGACY_LABEL = {"HEALTH": "OTHER", "GOVERNMENT_ID": "ID_NUMBER", "CUSTOMER_ID": "ID_NUMBER", "LOCATION": "LOCATION", "DATE": "DATE", "REFERENCE_NUMBER": "OTHER"}
# v2 class -> the entity types of v1 that moved to it (results/logs/v2_build/architect/v1_type_moves.json).
MOVED_TYPES = {
    "NATIONAL_ID": ("ar_dni", "at_bpk", "at_personalausweis_zmr", "be_eid_card_number", "be_national_register_number", "br_rg", "br_titulo_eleitor",
                    "ch_identity_card_number", "civil_registry_record_number", "co_cedula", "de_personalausweis_number", "es_dni", "es_nie", "fr_cni_number", "fr_nne",
                    "gb_electoral_roll_number", "identity_document_number_foreign", "it_carta_identita_number", "it_tessera_elettorale", "mx_curp", "mx_ine_voter_card",
                    "pt_cartao_cidadao_number", "us_voter_registration_number"),
    "TAX_ID": ("ar_cuil_cuit", "at_steuernummer", "au_tfn", "br_cpf", "co_nit_person", "de_etin", "de_steuer_id", "de_steuernummer", "fr_numero_fiscal", "gb_utr",
               "it_codice_fiscale", "mx_rfc_person", "pt_nif", "us_itin"),
    "SOCIAL_SECURITY_NUMBER": ("at_svnr", "au_centrelink_crn", "br_ctps", "br_pis_nis", "ca_sin", "ch_ahv", "de_rvnr", "es_nuss", "fr_nir", "gb_nino", "ie_ppsn",
                               "mx_nss", "pt_niss", "us_ssn"),
    "BIOMETRIC_ID": ("biometric_template_reference",),
    "TRAVEL_BOOKING_REFERENCE": ("eticket_number", "flight_booking_reference", "travel_booking_reference"),
    "PLACE_OF_BIRTH": ("place_of_birth",),
    "REGION_OR_COUNTRY": ("country", "region_or_state"),
    "TIMESTAMP": ("datetime_timestamp",),
    "HEALTH_CONDITION": ("allergy_or_intolerance", "cause_of_death", "diagnosis_or_condition", "disability_or_impairment", "pregnancy_or_reproductive_status",
                         "symptom_or_clinical_finding"),
    "MEDICATION": ("medication_dose", "medication_name"),
    "MEDICAL_PROCEDURE": ("medical_device_or_implant", "procedure_or_surgery", "therapy_or_care_service", "vaccination_status"),
    "MEDICAL_TEST_RESULT": ("lab_result_or_vital",),
    "MEDICAL_CODE": ("diagnosis_code", "treatment_code"),
    "GENETIC_DATA": ("genetic_finding",),
    "MENTAL_HEALTH": ("mental_health_condition",),
}
NEW_TYPES = {
    "SUBSTANCE_USE": ("tobacco_use", "alcohol_use", "drug_use", "substance_use_treatment", "addiction_or_dependence"),
    "MENTAL_HEALTH": ("psychotherapy_or_psychiatric_care", "self_harm_or_suicidality"),
    "REGION_OR_COUNTRY": ("supranational_area",),
}


@pytest.mark.parametrize("entity_id,label_class", [(entity_id, label_class) for label_class, entity_ids in MOVED_TYPES.items() for entity_id in entity_ids])
def test_the_class_of_a_moved_entity_type(entity_id, label_class):
    assert taxonomy.ENTITY[entity_id].label_class == label_class


def test_the_moved_types_are_those_of_the_architect():
    moves = json.loads((V2_BUILD / "architect/v1_type_moves.json").read_text())
    assert len(moves) == 76 == sum(map(len, MOVED_TYPES.values()))
    assert {entity_id: move["v2_class"] for entity_id, move in moves.items()} == {entity_id: name for name, entity_ids in MOVED_TYPES.items() for entity_id in entity_ids}
    # a move changes no status; package records-bank of wave 2 then gave the two travel types that were planned their makers (decision D43)
    made_in_wave_2 = {"eticket_number": "shape_only", "travel_booking_reference": "ready"}
    assert all(taxonomy.status(entity_id) == made_in_wave_2.get(entity_id, move["status"]) for entity_id, move in moves.items())
    # the one named exception to "a split keeps the legacy label" (decision D34.3, change M06): the number of a civil-status record
    assert taxonomy.legacy_label("civil_registry_record_number") == "ID_NUMBER" and taxonomy.masked_by_default("NATIONAL_ID")
    assert taxonomy.legacy_label("insurance_claim_number") == "OTHER" and taxonomy.ENTITY["insurance_claim_number"].label_class == "CASE_NUMBER"
    assert "forensic DNA profile" in " ".join(taxonomy.ENTITY["biometric_template_reference"].formats)  # stays BIOMETRIC_ID, not GENETIC_DATA


def test_families_give_the_class_of_label_space_v1():
    assert {name: len(members) for name, members in taxonomy.FAMILIES.items()} == {
        "HEALTH": 8, "GOVERNMENT_ID": 3, "CUSTOMER_ID": 2, "LOCATION": 3, "DATE": 2, "REFERENCE_NUMBER": 2}
    assert taxonomy.FAMILIES["HEALTH"] == taxonomy.HEALTH_CLASSES and set(taxonomy.FAMILIES["GOVERNMENT_ID"]) == {"NATIONAL_ID", "TAX_ID", "SOCIAL_SECURITY_NUMBER"}
    assert taxonomy.FAMILIES["CUSTOMER_ID"] == ("CUSTOMER_ID", "BIOMETRIC_ID") and taxonomy.FAMILIES["DATE"] == ("DATE", "TIMESTAMP")
    assert set(taxonomy.FAMILIES["LOCATION"]) == {"LOCATION", "REGION_OR_COUNTRY", "PLACE_OF_BIRTH"}
    assert taxonomy.FAMILIES["REFERENCE_NUMBER"] == ("REFERENCE_NUMBER", "TRAVEL_BOOKING_REFERENCE")
    assert "HEALTH" not in taxonomy.CLASS and "GOVERNMENT_ID" not in taxonomy.CLASS
    members = {member for members in taxonomy.FAMILIES.values() for member in members}
    assert len(members) == 20 and members <= set(taxonomy.CLASS)
    for name, family_members in taxonomy.FAMILIES.items():
        for member in family_members:
            assert taxonomy.family(member) == name
            assert taxonomy.CLASS[member].legacy_label == V1_LEGACY_LABEL[name], member  # the legacy label of a new class is that of its v1 class
    assert all(taxonomy.family(label_class.name) == label_class.name for label_class in taxonomy.CLASSES if label_class.name not in members)
    with pytest.raises(KeyError):
        taxonomy.family("HEALTH")
    # the annotator pass finds by family: the 18 annotated class names of v1 cover the 27 annotated classes of v2
    annotated = [label_class.name for label_class in taxonomy.CLASSES if label_class.completion == "annotated"]
    assert len(annotated) == 27 and len({taxonomy.family(name) for name in annotated}) == 18
    assert {taxonomy.family(name) for name in annotated} >= {"HEALTH", "LOCATION", "DATE"}


def test_the_class_texts_hold_the_rules_of_label_space_v2():
    def text(name: str) -> str:
        return f"{taxonomy.CLASS[name].definition} {taxonomy.CLASS[name].boundary}"

    # secrets (S11, M07)
    assert "placeholder" in text("API_KEY_TOKEN") and "placeholder" in text("PASSWORD") and "placeholder" in text("PRIVATE_KEY")
    assert "connection string" in text("API_KEY_TOKEN") and "connection string" in text("PASSWORD") and "connection string" in text("PRIVATE_KEY")
    assert "test key in full format" in text("API_KEY_TOKEN") and "AWS access key id" in text("API_KEY_TOKEN") and "client id" in text("API_KEY_TOKEN")
    assert "certificate" in text("API_KEY_TOKEN") and "fingerprint" in text("PRIVATE_KEY") and "bundle with its private key" in text("PRIVATE_KEY")
    assert "master secrets" in text("PRIVATE_KEY") and "field name" in text("PRIVATE_KEY") and "field name" in text("PASSWORD")
    assert "login:password" in text("PASSWORD")
    # a code of 8 to 12 digits is a PIN_OR_CODE: the text no longer says "short code"
    assert "8 to 12 digits" in text("PIN_OR_CODE") and "short code" not in text("PIN_OR_CODE").lower()
    # devices, accounts and the ids of a person (M07, M08, S10)
    assert "UDI" in text("DEVICE_ID") and "lot number" in text("DEVICE_ID") and "loan, mortgage or credit agreement" in text("BANK_ACCOUNT")
    for name in ("CUSTOMER_ID", "ONLINE_ID", "REFERENCE_NUMBER"):
        assert "UUID without a field name" in text(name) and "request, trace, build, tenant" in text(name), name
    assert "in every shape" in text("CUSTOMER_ID") and "in every shape" in text("HEALTH_ID") and "request, trace" in text("HEALTH_ID")
    assert "prior authorisation" in text("HEALTH_ID") and "prescription" in text("HEALTH_ID") and "RxBIN" in text("HEALTH_ID") and "group number" in text("HEALTH_ID")
    assert "claim number stays CASE_NUMBER" in text("HEALTH_ID") and "health insurer" in text("CASE_NUMBER") and "NATIONAL_ID" in text("CASE_NUMBER")
    # the criminal record (M05, S09)
    assert "politically" in text("CRIMINAL_RECORD") and "parking fine" in text("CRIMINAL_RECORD") and "no hit" in text("CRIMINAL_RECORD")
    assert "watch-list" in text("CRIMINAL_RECORD") and "driving ban" in text("CRIMINAL_RECORD") and "supervision measure" in text("CRIMINAL_RECORD")
    assert "victim of an offence against the person" in text("CRIMINAL_RECORD") and "protected witness" in text("CRIMINAL_RECORD")
    assert "sanction by the employer" in text("CRIMINAL_RECORD") and "OCCUPATION" in text("CRIMINAL_RECORD") and "sanction by the employer" in text("OCCUPATION")
    # the sensitive classes (M09)
    assert "meal" in text("RELIGION") and "menu" in text("RELIGION") and "explicit statement" in text("RELIGION") and "membership" in text("RELIGION")
    assert "works council" in text("POLITICAL_OR_UNION") and "professional association" in text("POLITICAL_OR_UNION")
    assert "membership" in text("SEXUAL_ORIENTATION") and "membership" in text("HEALTH_CONDITION") and "membership" in text("SUBSTANCE_USE")
    sensitive_rules = " ".join(taxonomy.__doc__.split()).partition("- Sensitive classes.")[2].partition("- Values are fictional.")[0]
    assert '"I" and "my" name a specific person' in sensitive_rules and "Membership" in sensitive_rules and "works council" in sensitive_rules
    # decision B7 of the lead (wave 3, package rules-2): a health field whose value is only a word like "none" is one span with its field
    assert "a bare yes or no is never a span" in sensitive_rules and "only a word like none is one span" in sensitive_rules
    # the health classes (M03, D44)
    assert "body part" in text("HEALTH_CONDITION") and "qualifier alone" in text("HEALTH_CONDITION") and "body site stay inside" in text("HEALTH_CONDITION")
    assert "event word alone" in text("HEALTH_CONDITION") and "event word alone" in text("MEDICAL_PROCEDURE")
    assert "receipt" in text("MEDICATION") and "Other products" in text("MEDICATION") and "one span" in text("MEDICATION")
    assert "methadone" in text("MEDICATION") and "methadone" in text("SUBSTANCE_USE") and "nicotine patches" in text("MEDICATION")
    assert "dementia" in text("MENTAL_HEALTH") and "burnout" in text("MENTAL_HEALTH") and "ADHD" in text("MENTAL_HEALTH") and "autism" in text("MENTAL_HEALTH")
    assert "F10 to F19" in text("MENTAL_HEALTH") and "mood word" in text("MENTAL_HEALTH") and "insomnia" in text("MENTAL_HEALTH")
    assert "Alzheimer's and Parkinson's disease" in text("HEALTH_CONDITION") and "insomnia" in text("HEALTH_CONDITION")
    assert "Maternity leave" in text("HEALTH_CONDITION") and "parental leave is OCCUPATION" in text("HEALTH_CONDITION") and "parental leave" in text("OCCUPATION")
    assert "Weight and height stay PHYSICAL_DESCRIPTION" in text("MEDICAL_TEST_RESULT") and "Weight and height stay PHYSICAL_DESCRIPTION" in text("PHYSICAL_DESCRIPTION")
    assert taxonomy.HEALTH_ORDER in text("HEALTH_CONDITION") and "first match wins" in text("HEALTH_CONDITION")
    order = [taxonomy.HEALTH_ORDER.index(f"{verb} {name}") for verb, name in [
        ("is", "MEDICAL_CODE"), ("is", "HEALTH_CONDITION"), ("is", "MEDICATION"), ("are", "MEDICAL_TEST_RESULT"), ("is", "GENETIC_DATA"), ("is", "SUBSTANCE_USE"),
        ("is", "MENTAL_HEALTH"), ("are", "MEDICAL_PROCEDURE")]]
    assert order == sorted(order) and taxonomy.HEALTH_ORDER.endswith("every other health fact is HEALTH_CONDITION.")
    for name in taxonomy.HEALTH_CLASSES:  # a code has no negation and no yes or no
        assert (taxonomy.HEALTH_COMMON in text(name)) == (name != "MEDICAL_CODE"), name
    assert "negation word stays outside" in taxonomy.HEALTH_COMMON and "a bare yes or no is never a span" in taxonomy.HEALTH_COMMON
    assert "is one span from the field name to that word" in taxonomy.HEALTH_COMMON and "Medication: none" in taxonomy.HEALTH_COMMON
    assert "closed" in text("MEDICAL_CODE") and "BIOMETRIC_ID" in text("GENETIC_DATA") and "DNA profile" in text("BIOMETRIC_ID")
    # places, dates and bookings
    assert "birth cue" in text("PLACE_OF_BIRTH") and "PLACE_OF_BIRTH" in text("LOCATION") and "REGION_OR_COUNTRY" in text("LOCATION")
    assert "Berlin, Genève, New York, Luxembourg" in text("LOCATION") and "Berlin, Genève, New York, Luxembourg" in text("REGION_OR_COUNTRY")
    assert "clock time inside the span" in text("TIMESTAMP") and "TIMESTAMP" in text("DATE") and "no clock time inside the span" in text("DATE")
    assert "TRAVEL_BOOKING_REFERENCE" in text("REFERENCE_NUMBER") and "frequent-flyer" in text("TRAVEL_BOOKING_REFERENCE")
    assert "scheme decides" in text("NATIONAL_ID") and "scheme decides" in text("TAX_ID") and "scheme decides" in text("SOCIAL_SECURITY_NUMBER")
    # no text names a class that is gone
    for label_class in taxonomy.CLASSES:
        assert not re.search(r"\b(GOVERNMENT_ID|HEALTH)\b", f"{label_class.definition} {label_class.boundary}"), label_class.name
        named = set(re.findall(r"\b[A-Z]{3,}(?:_[A-Z]+)+\b|\b(?:LOCATION|DATE|TIMESTAMP|AMOUNT|ORGANIZATION|OCCUPATION|MEDICATION|RELIGION|ETHNICITY|INCOME|GENDER)\b",
                               f"{label_class.definition} {label_class.boundary}"))
        assert named <= set(taxonomy.CLASS) | {"ALSO_MASKED_BY_DEFAULT", "NEVER_LABELLED_ADDRESSES", "YOUR_API_KEY", "DB_PASSWORD"}, (label_class.name, named - set(taxonomy.CLASS))


def test_the_removed_class_names_stand_only_in_the_families():
    source = Path(taxonomy.__file__).read_text()
    lines = [line for line in source.splitlines() if re.search(r"\bGOVERNMENT_ID\b|\bHEALTH\b", line)]
    assert lines == ['    "HEALTH": HEALTH_CLASSES,', '    "GOVERNMENT_ID": _IDENTITY_NUMBERS,']
    for entity_type in taxonomy.ENTITY_TYPES:
        assert entity_type.label_class in taxonomy.CLASS, entity_type.id
    # the module text keeps the three paragraphs that the annotator prompt takes from it
    starts = [line.removeprefix("- ") for line in taxonomy.__doc__.splitlines()]
    assert all(any(line.startswith(start) for line in starts) for start in ("Sensitive classes.", "One span holds street", "Left out on purpose"))
    assert "REGION_OR_COUNTRY" in " ".join(taxonomy.__doc__.split()).partition("- One span holds street")[2].partition("- Sensitive classes.")[0]


def test_the_entity_types_that_label_space_v2_adds():
    for label_class, entity_ids in NEW_TYPES.items():
        for entity_id in entity_ids:
            entity_type = taxonomy.ENTITY[entity_id]
            # the health types are planted from pools since wave 2 of round 5; the areas are a closed list of a pool since wave 3 (package pools-places)
            source = "pool"
            assert entity_type.label_class == label_class and entity_type.source == source and entity_type.countries == taxonomy.ALL, entity_id
            languages = {language for form in entity_type.formats for language in taxonomy.format_languages(form)}
            assert languages == set(taxonomy.LANGUAGE_COUNTRIES), entity_id  # an example in each of the six languages
            assert len(entity_type.lookalikes) >= 2 and entity_type.notes.startswith(source.capitalize()), entity_id
            assert taxonomy.status(entity_id) == "ready"
    substance = " ".join(lookalike for entity_id in NEW_TYPES["SUBSTANCE_USE"] for lookalike in taxonomy.ENTITY[entity_id].lookalikes)
    assert "leaflet" in substance and "menu" in substance and "policy" in substance
    area = " ".join((*taxonomy.ENTITY["supranational_area"].formats, taxonomy.ENTITY["supranational_area"].notes))
    assert all(name in area for name in ("Europe", "EU", "Schengen", "Benelux", "Mercosur"))
    # an addiction is no longer an example of the mental-health type, and psychotherapy none of the care-service type
    assert not any("dependence" in form for form in taxonomy.ENTITY["mental_health_condition"].formats)
    assert not any("psych" in form for form in taxonomy.ENTITY["therapy_or_care_service"].formats)
    # the makers find a format by its description: the descriptions of v1 stay
    assert [taxonomy.description_of(form) for form in taxonomy.ENTITY["mental_health_condition"].formats] == ["en", "fr", "de", "es", "en"]
    assert [taxonomy.description_of(form) for form in taxonomy.ENTITY["therapy_or_care_service"].formats] == ["en", "en", "fr", "de", "en", "appointment line"]
    # where the documents list them: the notes of a clinician through _ALSO_LISTED, the two forms through their own list. Package doc-lists
    # (wave 3) added the further notes, reports and talks of _ALSO_LISTED_ROUND_5.
    health_types = NEW_TYPES["SUBSTANCE_USE"] + NEW_TYPES["MENTAL_HEALTH"]
    notes = ("health_discharge_summary", "health_progress_note", "health_referral_letter", "health_therapy_note", "health_triage_note")
    for entity_id in health_types:
        assert taxonomy._ALSO_LISTED[entity_id][:len(notes)] == notes and taxonomy.special_category(entity_id) == "health", entity_id
        for document_id in notes + ("health_intake_form", "health_history_questionnaire"):
            assert entity_id in taxonomy.DOCUMENT[document_id].entity_types, (document_id, entity_id)
    assert {taxonomy.DOCUMENT[document_id].layout for document_id in ("health_intake_form", "health_history_questionnaire")} == {"form"}
    areas = taxonomy._ALSO_LISTED["supranational_area"]
    assert len(areas) >= 5 and all(taxonomy.DOCUMENT[document_id].layout in ("prose", "letter") and "country" in taxonomy.DOCUMENT[document_id].entity_types
                                   for document_id in areas)
    assert set(areas) == {document_type.id for document_type in taxonomy.DOCUMENT_TYPES if document_type.layout in ("prose", "letter")
                          and "country" in document_type.entity_types and not document_type.id.endswith("_pdf_text")}
    assert "legal_case_law_opinion" in areas  # an opinion of a European court names the member states and the Union (fix round of wave 3)


def test_the_special_category_of_the_health_classes():
    """Without the eight classes in SPECIAL_CATEGORY_OF_CLASS the rule "two special categories at most" stops for health without an error."""
    assert {name for name, category in taxonomy.SPECIAL_CATEGORY_OF_CLASS.items() if category == "health"} == set(taxonomy.HEALTH_CLASSES)
    assert set(taxonomy.SPECIAL_CATEGORY_OF_CLASS) <= set(taxonomy.CLASS)
    for name in taxonomy.HEALTH_CLASSES:
        assert taxonomy.CLASS[name].group == "special_category" and taxonomy.entity_types_of(name), name
        assert all(taxonomy.special_category(entity_type.id) == "health" for entity_type in taxonomy.entity_types_of(name)), name
    assert taxonomy.special_category("civil_registry_record_number") == "" and taxonomy.special_category("supranational_area") == ""


def test_every_entity_type_of_the_biometric_class_is_a_special_category():
    """Item C11 of the second gate of wave 2: SPECIAL_CATEGORY_OF_TYPE held one of the three types of BIOMETRIC_ID, so the rule "two special
    categories at most" and the check on forms, tables and files did not see the number of a fingerprint file or an encoded template."""
    biometric = {entity_type.id for entity_type in taxonomy.entity_types_of("BIOMETRIC_ID")}
    assert biometric >= {"biometric_template_reference", "biometric_enrolment_or_file_number", "biometric_template_encoded_short"}
    assert {entity_id for entity_id, category in taxonomy.SPECIAL_CATEGORY_OF_TYPE.items() if category == "biometric id"} == biometric
    assert all(taxonomy.special_category(entity_id) == "biometric id" for entity_id in biometric)
    # a form, a table or a file holds one only through its own list (the import check of _ALSO_LISTED and _MORE_VALUES)
    on_records = {document_type.id for document_type in taxonomy.DOCUMENT_TYPES if document_type.layout in taxonomy.RECORD_LAYOUTS and biometric & set(document_type.entity_types)}
    assert {"police_booking_sheet", "police_custody_record", "immigration_visa_application", "compliance_dsar_response_package"} <= on_records
    assert not any(document_id in on_records for entity_id in biometric for document_id in taxonomy._ALSO_LISTED.get(entity_id, ()))
    # the review of round 3 stays: a door event names the badge, the stored template is in the enrolment data
    assert not biometric & listed_by("security_badge_access_log")


def test_the_floors_of_label_space_v2():
    """Decision D41: the class floors of the new classes, the floor of one language, and the share of two machine formats."""
    masked = ("NATIONAL_ID", "TAX_ID", "SOCIAL_SECURITY_NUMBER", "BIOMETRIC_ID", "TRAVEL_BOOKING_REFERENCE", "PLACE_OF_BIRTH")
    sensitive = ("MEDICATION", "MEDICAL_PROCEDURE", "MEDICAL_TEST_RESULT", "MEDICAL_CODE", "MENTAL_HEALTH", "SUBSTANCE_USE", "GENETIC_DATA")
    assert taxonomy.CLASS_FLOORS == {**dict.fromkeys(masked, 3400), **dict.fromkeys(sensitive, 2600)}
    assert all(taxonomy.masked_by_default(name) for name in masked) and all(taxonomy.CLASS[name].tier == "sensitive" for name in sensitive)
    assert not {"HEALTH_CONDITION", "REGION_OR_COUNTRY", "TIMESTAMP"} & set(taxonomy.CLASS_FLOORS)  # no floor change: the estimate of today is above the target
    assert taxonomy.LANGUAGE_FLOORS == {("SOCIAL_SECURITY_NUMBER", "it"): 1300, ("RESIDENCE_PERMIT", "de"): 1300, ("RESIDENCE_PERMIT", "it"): 1300}
    assert all(name in taxonomy.CLASS and language in taxonomy.LANGUAGE_COUNTRIES for name, language in taxonomy.LANGUAGE_FLOORS)
    # the machine formats of banks and trade (D40 B4), and since wave 3 the two document types of legal citations at 1% each (D40, package
    # legal-dates). No class of D41 got a floor for a core document type: a floor of 0.004 gives a cap of 24 sheets in 5,000, under the
    # cap of 36 of every document type, so it adds no capacity. Step before gate G4 (engineer a of package sampler-2, lead decision B2):
    # the article master file has a floor, because it gives the files of fixed-width records their sheets without a masked value.
    assert taxonomy.DOCUMENT_FLOORS == {
        "banking_swift_mt103": 0.003, "company_edi_order_message": 0.002, "banking_mt940_statement": 0.009, "banking_bai2_file": 0.005,
        "legal_case_law_opinion": 0.01, "legal_citation_rows": 0.01, "retail_article_master_file": 0.008}
    assert all(0 < share <= 0.01 for share in taxonomy.DOCUMENT_FLOORS.values()) and set(taxonomy.DOCUMENT_FLOORS) <= set(taxonomy.DOCUMENT)


def test_no_marker_line_of_round_5_is_left():
    """Rule C2 of build round 5: a package of wave 2 or 3 put its entries right after its own marker line (a comment
    line with "r5:", the table and the package key) in taxonomy.py and in the tables of the tests. The round is closed at gate G4 and the lines are out: no source
    file and no test file holds one."""
    marker = "# -- " + "r5:"  # in two parts: this file must not hold the text of a marker line
    root = Path(__file__).resolve().parents[1]
    files = sorted([*(root / "src/piily").rglob("*.py"), *(root / "tests").rglob("*.py")])
    assert {Path(taxonomy.__file__).resolve(), Path(__file__).resolve(), root / "tests/test_makers_registry.py"} <= set(files)
    assert {str(path.relative_to(root)): path.read_text().count(marker) for path in files if marker in path.read_text()} == {}


def test_entity_types_are_complete():
    for entity_type in taxonomy.ENTITY_TYPES:
        label_class = taxonomy.CLASS[entity_type.label_class]
        assert entity_type.source in taxonomy.SOURCES, entity_type.id
        assert entity_type.match in taxonomy.MATCHES and entity_type.evidence in taxonomy.EVIDENCES, entity_type.id
        assert set(entity_type.countries) <= set(taxonomy.COUNTRY_KEYS), entity_type.id
        assert entity_type.formats, entity_type.id
        assert entity_type.cues and entity_type.lookalikes, entity_type.id
        assert taxonomy.status(entity_type.id) in taxonomy.STATUSES
        if entity_type.source != "sheet":
            assert entity_type.notes, f"{entity_type.id}: a pool or annotator type says why in its notes"
        if entity_type.source == "annotator":
            assert label_class.completion == "annotated", f"{entity_type.id}: no sheet value in a closed class"
        elif label_class.tier == "sensitive":
            assert entity_type.match == "placed_occurrence", f"{entity_type.id}: a sensitive term is labelled only where the sheet places it"


def test_status_of_entity_types():
    for entity_id in taxonomy.SHAPE_ONLY_TYPES:
        assert taxonomy.status(entity_id) == "shape_only", entity_id
    planned = {entity_type.id for entity_type in taxonomy.ENTITY_TYPES if taxonomy.status(entity_type.id) == "planned"}
    assert planned >= {entity_type.id for entity_type in taxonomy.unverified()}
    assert all(not taxonomy.verified_formats(entity_id) for entity_id in planned)
    assert taxonomy.status("br_cpf") == "ready" and taxonomy.status("phone_fr") == "ready"
    assert len(taxonomy.verified_formats("phone_co")) == len(taxonomy.ENTITY["phone_co"].formats) - 1  # the Bogotá landline is marked
    # after the web check of the permit and licence formats: a sourced type is ready, a type with one sourced line offers that line only
    assert taxonomy.status("de_steuernummer") == "ready" and taxonomy.status("br_rg") == "planned"
    assert [taxonomy.description_of(form).split(",")[0] for form in taxonomy.verified_formats("driving_licence_ca")] == ["Ontario"]
    # after the web check of the health, professional and vehicle formats: a finding with Wikipedia as its only source is not applied
    assert taxonomy.status("br_cns") == "ready" and taxonomy.status("ch_zsr_number") == "ready" and taxonomy.status("plate_au") == "planned"
    assert [taxonomy.description_of(form).split()[0] for form in taxonomy.verified_formats("vehicle_document_number")] == ["GB"]
    # after the web check of the property, case and tech formats: a type whose only sources are portals, the press or Wikipedia stays planned,
    # and a type for all countries offers only the lines of the countries that have a source
    assert taxonomy.status("es_cups") == "ready" and taxonomy.status("fr_pdl_pce") == "shape_only" and taxonomy.status("at_company_numbers") == "shape_only"
    assert all(taxonomy.status(entity_id) == "planned" for entity_id in ["pt_cpe", "at_zaehlpunkt", "device_serial_number", "password_hash"])
    # build round 5: the 13 digits of an e-ticket are known and its check digit is not; a booking reference has a free shape and a cue (decision D43)
    assert taxonomy.status("eticket_number") == "shape_only" and taxonomy.status("travel_booking_reference") == "ready"
    assert [taxonomy.description_of(form).split(",")[0] for form in taxonomy.verified_formats("land_register_reference")] == ["ES referencia catastral", "CH E-GRID"]
    # wave 3 of round 5 (web check): France, Portugal and Mexico, and the forms of the courts of the European Union; batch 5 (item S7) took
    # out the form of before 1989 (a bare 106/77 as the own number of a row sheet), so two forms of these courts are left
    assert [taxonomy.description_of(form).split()[0] for form in taxonomy.verified_formats("court_case_number")] == ["US", "FR,", "DE,", "PT,", "MX,", "EU", "EU"]
    assert not any("before 1989" in form for form in taxonomy.ENTITY["court_case_number"].formats)
    assert not any("CIP13" in form for form in taxonomy.verified_formats("treatment_code"))  # sourced, but the maker makes a PZN only


def test_no_sample_constant_is_an_example():
    constants = taxonomy.NEVER_LABELLED_CONSTANTS + taxonomy.NEVER_LABELLED_ADDRESSES
    assert {"BBBBBBBBQR648597", "1Z999AA10123456784", "34191.79001 01043.510047 91020.150008", "9774d56d682e549c"} <= set(constants)
    for entity_type in taxonomy.ENTITY_TYPES:
        for form in entity_type.formats:
            values = {taxonomy.example_of(form), *taxonomy.spans_of(form)}
            assert not values & set(constants), form
            assert not [constant for constant in constants if len(constant) > 12 and constant in taxonomy.example_of(form)], form  # a sample inside a longer example


# ---------- formats: description, example, span ----------

ALL_FORMATS = [(entity_type, form) for entity_type in taxonomy.ENTITY_TYPES for form in entity_type.formats]


def test_every_format_splits_into_description_and_example():
    for entity_type, form in ALL_FORMATS:
        description, example = taxonomy.description_of(form), taxonomy.example_of(form)  # example_of raises when the span brackets do not match
        assert description and description == description.strip() and ": " not in description, form
        assert form == f"{description}: {form.partition(': ')[2]}"
        assert example and example == example.strip(), form
        spans = taxonomy.spans_of(form)
        assert spans and all(span and span == span.strip() and "\n" not in span for span in spans), form
        assert all(span in example for span in spans), form
        assert not set("［］") & set(example), form  # example_of gives the brackets of the text as plain brackets


def test_an_example_may_hold_the_separator():
    description = {entity_id: [taxonomy.description_of(form) for form in taxonomy.ENTITY[entity_id].formats]
                   for entity_id in ["bearer_or_session_token", "generic_api_key", "encoded_secret_material", "balance_or_debt", "social_handle", "app_signing_secret"]}
    assert {"bearer header", "session cookie"} <= set(description["bearer_or_session_token"])
    # the Base64 of login:password is a PASSWORD since label space v2 (change M07): its header is a format of basic_auth_encoded
    assert "basic auth header" not in description["bearer_or_session_token"]
    assert "basic auth header" in [taxonomy.description_of(form) for form in taxonomy.ENTITY["basic_auth_encoded"].formats]
    assert "40 letters and digits in a header" in description["generic_api_key"]
    assert description["encoded_secret_material"] == ["Kubernetes Secret value", "kubeconfig"]
    assert "fr" in description["balance_or_debt"] and "with platform cue" in description["social_handle"] and "Laravel" in description["app_signing_secret"]
    form = next(form for form in taxonomy.ENTITY["bearer_or_session_token"].formats if form.startswith("bearer header"))
    assert taxonomy.example_of(form).startswith("Authorization: Bearer ") and taxonomy.spans_of(form) == (taxonomy.example_of(form).removeprefix("Authorization: Bearer "),)
    with pytest.raises(ValueError):
        taxonomy.example_of("broken: MRN [00482917")
    with pytest.raises(ValueError):
        taxonomy.spans_of("broken: MRN 00482917]")


def test_brackets_of_the_text_are_not_span_brackets():
    text_brackets = {(entity_type.id, taxonomy.description_of(form)): (taxonomy.example_of(form), taxonomy.spans_of(form))
                     for entity_type, form in ALL_FORMATS if set("［］") & set(form)}
    assert text_brackets == {
        ("ipv6_address", "with port"): ("[2001:db8::1]:443", ("2001:db8::1",)),
        ("ipv4_public", "in a mail header"): ("Received: from [198.51.100.14]", ("198.51.100.14",)),
        ("gps_decimal_degrees", "GeoJSON order (longitude first)"): ("[4.83566, 45.76404]", ("4.83566, 45.76404",)),
        ("push_notification_token", "Expo"): ("ExponentPushToken[xK4829aBcDeFgHiJkLmNoP]", ("ExponentPushToken[xK4829aBcDeFgHiJkLmNoP]",)),
    }


def test_the_span_of_an_ip_address_is_the_address_alone():
    for entity_id in ["ipv4_public", "ipv4_private", "ipv6_address"]:
        for form in taxonomy.ENTITY[entity_id].formats:
            (span,) = taxonomy.spans_of(form)
            assert ipaddress.ip_address(span), form  # raises for a port, a prefix length, a zone index or a bracket
    shown = {taxonomy.example_of(form) for entity_id in ["ipv4_public", "ipv4_private", "ipv6_address"] for form in taxonomy.ENTITY[entity_id].formats}
    assert {"203.0.113.47:8443", "172.16.4.0/24", "[2001:db8::1]:443", "fe80::1c2d:3eff:fe4f:5a6b%eth0"} <= shown


def test_a_cue_word_is_never_in_the_span():
    spans = {(entity_type.id, taxonomy.example_of(form)): taxonomy.spans_of(form) for entity_type, form in ALL_FORMATS}
    for entity_id, example, span in [
            ("medical_record_number", "MRN 00482917", "00482917"), ("card_security_code", "CVV 482", "482"), ("bar_or_notary_number", "Bar No. 248291", "248291"),
            ("diagnosis_code", "CID-10 J45", "J45"), ("fax_number", "Fax: +49 30 23125 199", "+49 30 23125 199"), ("date_of_death", "died on 3 May 2024", "3 May 2024"),
            ("customer_number", "customer no. K-4829175", "K-4829175"), ("staff_badge_number", "Badge 004417", "004417"), ("pin_numeric", "PIN 4827", "4827"),
            ("one_time_code", "TAN 739104", "739104"), ("asset_tag", "ASSET 0098812", "0098812"), ("social_handle", "IG: cam.dpt", "cam.dpt"),
            ("person_signature_block", "/s/ Ginevra Bellandi", "Ginevra Bellandi"), ("br_conselho_registration", "CRM/SP 148291", "148291"),
            ("authority_file_number", "UR-Nr. 1234/2026", "1234/2026"), ("account_or_user_id", "<@U024BE7LH>", "U024BE7LH"),
            ("de_company_numbers", "HRB 148291 (Amtsgericht München)", "HRB 148291")]:
        assert spans[entity_id, example] == (span,), (entity_id, example)
    # a prefix that is printed as part of the number stays in the span (the referral and the specimen number left healthcare_visit_number
    # for the types of package health-ids in wave 3 of round 5)
    for entity_id, example in [("health_authorisation_or_referral_number", "RFL-558210"), ("order_accession_specimen_or_report_number", "S24-18834"),
                               ("professional_licence_generic", "FCL.PPL 48291"),
                               ("ch_uid", "CHE-615.098.092 MWST"), ("fr_siren_siret_tva", "RCS Lyon B 754 801 819")]:
        assert spans[entity_id, example] == (example,), (entity_id, example)


def test_split_spans_and_single_spans():
    def pieces(entity_id: str, start: str) -> tuple[str, ...]:
        return taxonomy.spans_of(next(form for form in taxonomy.ENTITY[entity_id].formats if form.startswith(start)))

    assert pieces("hostname_personal_device", "with a name") == ("Maries", "-MacBook-Pro.local")
    assert pieces("hostname_personal_device", "with a login") == ("LAPTOP-", "MDUPONT")
    assert pieces("bank_account_us", "routing + account") == ("078328028", "482917560384")
    assert [len(piece) for piece in pieces("mrz_passport_td3", "2 lines")] == [44, 44]
    assert [len(piece) for piece in pieces("mrz_id_card_td1", "3 lines")] == [30, 30, 30]
    assert all([len(piece) for piece in taxonomy.spans_of(form)] == [36, 36] for form in taxonomy.ENTITY["mrz_td2_or_visa"].formats)
    assert pieces("address_structured_syntax", "vCard") == ("12 rue des Lilas", "Lyon", "69003", "France")
    assert pieces("address_structured_syntax", "address split in JSON fields") == ("12 rue des Lilas", "Lyon", "69003")
    # the number with its extension, and the street line with its unit, are one span
    for entity_id in ["phone_extension", "address_unit"]:
        for form in taxonomy.ENTITY[entity_id].formats:
            assert taxonomy.spans_of(form) == (taxonomy.example_of(form),) and len(taxonomy.example_of(form).split()) >= 3, form
    for entity_id in ["hostname_personal_device", "bank_account_us", "mrz_passport_td3", "address_structured_syntax"]:
        assert "makers.Made.parts" in taxonomy.ENTITY[entity_id].notes, entity_id
    assert "ONE PHONE span" in taxonomy.ENTITY["phone_extension"].notes and "ONE STREET_ADDRESS span" in taxonomy.ENTITY["address_unit"].notes


def test_a_card_uid_does_not_look_like_a_mac_address():
    (example,) = [taxonomy.example_of(form) for form in taxonomy.ENTITY["staff_badge_number"].formats if form.startswith("card UID")]
    assert len(example.split(":")) in (4, 7, 10)


def test_a_name_inside_a_thing_has_one_rule():
    texts = [taxonomy.CLASS["PERSON_NAME"].boundary, taxonomy.CLASS["ORGANIZATION"].boundary, taxonomy.VARIATION["name_inside_a_thing"].description, taxonomy.__doc__]
    for text in (" ".join(text.split()) for text in texts):
        assert "Praxis Dr. Anna Keller" in text and "Cabinet Maître Dupont" in text and "Studio Legale Avv. Marco Bellandi" in text  # the practice of that person
        assert "lycée Jean-Moulin" in text and "Cabinet Martin" in text  # a name that commemorates, and a surname alone


# ---------- formats: who uses one ----------

def test_descriptions_name_languages_and_countries():
    assert taxonomy.format_languages("fr mutuelle: x") == ("fr",) and taxonomy.format_languages("German form: x") == ("de",)
    assert taxonomy.format_languages("double surname (es, pt): x") == ("es", "pt")
    assert taxonomy.format_languages("clave de elector, 18 characters: x") == ()  # a word of the description, not a language code
    assert taxonomy.format_languages("PT Cartão de Cidadão PIN de autenticação, 4 digits: x") == ()
    assert taxonomy.format_names_country("UK grid reference: x", "GB") and not taxonomy.format_names_country("UK grid reference: x", "US")
    assert taxonomy.format_names_country("CH_FR (UNVERIFIED): x", "CH_FR") and not taxonomy.format_names_country("CH_FR (UNVERIFIED): x", "CH_DE")
    assert taxonomy.format_names_country("CH canton: x", "CH_DE") and taxonomy.format_names_country("CA (MCC 302): x", "QC")
    # one description names a language and countries: it is used for both (see "Formats" in the module text)
    both = {taxonomy.description_of(form) for _, form in ALL_FORMATS
            if taxonomy.format_languages(form) and any(taxonomy.format_names_country(form, country) for country in taxonomy.COUNTRY_KEYS)}
    assert both == {"dotted (de, CH, IT)"}
    # a language is named by a word of the description, never by a word of the example
    assert all(taxonomy.description_of(form) in taxonomy.LANGUAGE_COUNTRIES or taxonomy.description_of(form)[0].isupper() or "(" in form or form.startswith("fr mutuelle")
               for _, form in ALL_FORMATS if taxonomy.format_languages(form))


def test_formats_for_a_country_and_a_language():
    def offered(entity_id: str, country: str, lang: str | None = None) -> set[str]:
        return {taxonomy.description_of(form) for form in taxonomy.formats_for(entity_id, country, lang)}

    dotted = "dotted (de, CH, IT)"
    assert all(dotted in offered("date_of_birth_numeric", country, lang) for country, lang in [("DE", "de"), ("AT", "de"), ("CH_DE", "de"), ("CH_FR", "fr"), ("IT", "it")])
    assert dotted not in offered("date_of_birth_numeric", "US", "en") and dotted not in offered("date_of_birth_numeric", "FR", "fr")
    assert "US month first" in offered("date_of_birth_numeric", "US", "en") and "US month first" not in offered("date_of_birth_numeric", "GB", "en")
    assert offered("date_of_birth_written", "MX", "es") == {"es"} and offered("date_of_birth_written", "CH_FR", "fr") == {"fr"}
    assert offered("medical_record_number", "BR", "pt") == {"pt", "BR"} and offered("medical_record_number", "PT", "pt") == {"pt"}
    assert "UK grid reference" in offered("geo_short_code", "GB", "en") and "UK grid reference" not in offered("geo_short_code", "IE", "en")
    assert offered("phone_extension", "BR", "pt") == {"BR"} and offered("phone_extension", "PT", "pt") == set()
    assert offered("person_full_name", "ES", "es") == {"given name + surname", "double surname (es, pt)", "with particle"}
    # the call without a language ignores the names of languages, as before the language rule
    assert offered("date_of_birth_written", "MX") == {"en", "fr", "de", "es", "it", "pt"}
    assert dotted in offered("date_of_birth_numeric", "IT") and dotted not in offered("date_of_birth_numeric", "DE")
    for entity_id in ["date_of_birth_numeric", "phone_extension", "medical_record_number", "imsi"]:  # with a language: never more formats
        for language, countries in taxonomy.LANGUAGE_COUNTRIES.items():
            for country in countries:
                assert offered(entity_id, country, language) <= offered(entity_id, country) | {dotted}


MOBILE_COUNTRY_CODE = {"US": "310", "GB": "234", "IE": "272", "AU": "505", "CA": "302", "QC": "302", "FR": "208", "BE": "206", "CH_FR": "228", "CH_DE": "228", "ES": "214",
                       "MX": "334", "AR": "722", "CO": "732", "DE": "262", "AT": "232", "IT": "222", "PT": "268", "BR": "724"}
CALLING_CODE = {"US": "1", "GB": "44", "IE": "353", "AU": "61", "CA": "1", "QC": "1", "FR": "33", "BE": "32", "CH_FR": "41", "CH_DE": "41", "ES": "34", "MX": "52",
                "AR": "54", "CO": "57", "DE": "49", "AT": "43", "IT": "39", "PT": "351", "BR": "55"}


@pytest.mark.parametrize("country", taxonomy.COUNTRY_KEYS)
def test_a_sim_has_the_codes_of_its_country(country):
    language = next(language for language, countries in taxonomy.LANGUAGE_COUNTRIES.items() if country in countries)
    (imsi,) = taxonomy.formats_for("imsi", country, language)
    assert f"(MCC {MOBILE_COUNTRY_CODE[country]})" in imsi and re.fullmatch(MOBILE_COUNTRY_CODE[country] + r"\d{12}", taxonomy.example_of(imsi))
    cards = taxonomy.formats_for("iccid", country, language)
    assert cards and all(re.fullmatch("89" + CALLING_CODE[country] + r"\d+", taxonomy.example_of(form)) and len(taxonomy.example_of(form)) in (19, 20) for form in cards)


def test_landlines_have_three_area_codes_or_more():
    """The area code of a landline follows the home region of the person (the lead's decision D19): the codes stand in the table of the
    contact makers, by region, and no longer in the format texts of the taxonomy."""
    for country in ("BE", "AR", "AT", "PT", "IE", "CH_DE", "CH_FR", "IT", "MX"):
        assert len({code for codes in contact.REGION_AREAS[country].values() for code in codes}) >= 3, country


def test_member_numbers_without_a_group():
    for language, countries in taxonomy.LANGUAGE_COUNTRIES.items():
        for country in countries:
            plain = [form for form in taxonomy.formats_for("health_insurance_member_number", country, language) if "group" not in taxonomy.description_of(form)]
            assert plain and all(len(taxonomy.spans_of(form)) == 1 for form in plain), country
            if country != "US":
                assert len(plain) == len(taxonomy.formats_for("health_insurance_member_number", country, language)), country


def test_no_lookalike_is_an_example_of_the_same_class():
    for label_class in taxonomy.CLASSES:
        entity_types = taxonomy.entity_types_of(label_class.name)
        for entity_type in entity_types:
            examples = {example_of(form)[1] for other in entity_types if other is not entity_type for form in other.formats}
            for lookalike in entity_type.lookalikes:
                if re.search(r"[A-Z_]{4,}\)$", lookalike):  # names its own class in brackets: a neighbour type, not a hard negative
                    continue
                samples = {sample.strip() for group in re.findall(r"\(([^)]*)\)", lookalike) for sample in group.split(",")}
                assert not samples & examples, f"{entity_type.id}: {lookalike}"


def test_german_documents_use_the_card_alphabet():
    allowed = set("0123456789CFGHJKLMNPRTVWXYZ")
    values = [example_of(form)[1] for entity_id in ["de_personalausweis_number", "passport_de"] for form in taxonomy.ENTITY[entity_id].formats]
    values.append(example_of(taxonomy.ENTITY["de_aufenthaltstitel"].formats[0])[1])
    values.append(example_of(taxonomy.ENTITY["mrz_id_card_td1"].formats[0])[1][5:14])  # the document number in the German TD1 example
    assert all(set(value) <= allowed for value in values), values


def test_document_types_resolve():
    referenced = set(taxonomy.BACKGROUND)
    no_person_classes = set(taxonomy.NO_PERSON_CLASSES) | {label_class.name for label_class in taxonomy.CLASSES if label_class.tier == "context"}
    for document_type in taxonomy.DOCUMENT_TYPES:
        assert document_type.domain in taxonomy.DOMAIN, document_type.id
        assert document_type.layout in taxonomy.LAYOUTS, document_type.id
        assert set(document_type.countries) <= set(taxonomy.COUNTRY_KEYS), document_type.id
        assert len(set(document_type.entity_types)) == len(document_type.entity_types), document_type.id
        assert set(document_type.entity_types) <= set(taxonomy.ENTITY), document_type.id
        assert document_type.notes, document_type.id
        if document_type.no_person:
            assert {taxonomy.ENTITY[entity_id].label_class for entity_id in document_type.entity_types} <= no_person_classes, document_type.id
        else:
            for country in document_type.countries or taxonomy.COUNTRY_KEYS:
                assert any(not taxonomy.ENTITY[entity_id].countries or country in taxonomy.ENTITY[entity_id].countries
                           for entity_id in document_type.entity_types), f"{document_type.id} has no value for {country}"
        referenced |= set(document_type.entity_types)
    assert referenced == set(taxonomy.ENTITY), sorted(set(taxonomy.ENTITY) - referenced)
    assert all(taxonomy.document_types_of(domain.key) for domain in taxonomy.DOMAINS)
    assert set(taxonomy.LAYOUTS) == {document_type.layout for document_type in taxonomy.DOCUMENT_TYPES}
    assert all(taxonomy.CLASS[taxonomy.ENTITY[entity_id].label_class].tier == "context" for entity_id in taxonomy.BACKGROUND)
    assert set(taxonomy.MIN_SHEET_VALUES) <= set(taxonomy.LAYOUTS)


def test_every_class_is_in_enough_document_types():
    in_background = {taxonomy.ENTITY[entity_id].label_class for entity_id in taxonomy.BACKGROUND}
    counts = Counter(label_class for document_type in taxonomy.DOCUMENT_TYPES
                     for label_class in {taxonomy.ENTITY[entity_id].label_class for entity_id in document_type.entity_types})
    # the list reviews of round 3 took the wallet and the private key out of the documents that do not hold them: 14 document types each.
    # Round 4: a blind reader found a wallet address in the chat log of a game; 13 document types list a wallet.
    below = {name: counts[name] for name in taxonomy.CLASS if name not in in_background and counts[name] < 13}
    assert not below, below


def test_the_document_types_of_a_class_with_a_floor_of_its_own_hold_its_target():
    """Decision D41.3: the document types that list a class of taxonomy.CLASS_FLOORS in a language, each at its cap in a plan of 5,000
    sheets per language, hold 1.5 times the target of the class, and they are 8 or more. The target is the share of the floor that the
    plan report uses; a pair of taxonomy.LANGUAGE_FLOORS has the lower floor of its language. Counted as the plan report counts it
    (wide_sheets.plan): the types that a maker serves in the language, on the document types of its countries. Measured before the
    lists of package doc-lists: BIOMETRIC_ID 5 document types, GENETIC_DATA 4, SUBSTANCE_USE and MEDICAL_CODE 9, TRAVEL_BOOKING_REFERENCE 12."""
    from piily.synth import wide_sheets

    short = {}
    for lang in taxonomy.LANGUAGE_COUNTRIES:
        serving, floors, quota = wide_sheets.served_types(lang), wide_sheets.class_floors(lang), wide_sheets.Quota.of(lang, wide_sheets.TARGET_PER_LANG, {})
        for label_class in {*taxonomy.CLASS_FLOORS, *(name for name, language in taxonomy.LANGUAGE_FLOORS if language == lang)}:
            members = [type_id for type_id in serving if taxonomy.ENTITY[type_id].label_class == label_class]
            listing = {document for type_id in members for country in serving[type_id] for document in wide_sheets._listing(country, lang).get(type_id, ())}
            capacity, target = sum(quota.cap_of(document) for document in listing), floors[label_class] * wide_sheets.TARGET_SHARE
            if members and (len(listing) < wide_sheets.LEAST_LISTING or capacity < wide_sheets.CAPACITY_FACTOR * target):
                short[label_class, lang] = (len(listing), capacity, round(wide_sheets.CAPACITY_FACTOR * target))
    assert not short, short
    assert wide_sheets.CAPACITY_FACTOR == 1.5 and wide_sheets.LEAST_LISTING == 8 and wide_sheets.TARGET_PER_LANG == 5000


# The entity types that the packages of wave 2 of build round 5 added (makers-ids, makers-codes, records-bank, pools-health).
WAVE_2_TYPES = (
    "tax_id_other_country", "social_security_number_other_country", "residence_permit_other_country", "driving_licence_es", "driving_licence_ar",
    "driving_licence_co", "cl_rut", "pe_dni", "ec_cedula", "uy_ci", "ve_ci", "py_ci", "nl_bsn", "pl_pesel", "in_aadhaar", "us_state_id_card_number",
    "sponsorship_or_application_reference", "tachograph_driver_card_number", "access_code_long", "device_pairing_or_setup_code",
    "eprescription_access_code", "basic_auth_encoded", "oauth_client_secret", "identity_provider_token", "secret_manager_token",
    "totp_seed_or_otpauth_uri", "master_or_unseal_key", "pem_private_key_escaped_one_line", "one_line_private_key_other_format",
    "medical_device_serial_or_udi", "lab_or_billing_code", "blood_type", "genotype_or_rsid", "pharmacogenetic_or_hla_type",
    "raw_sequence_or_variant_file_line", "biometric_enrolment_or_file_number", "biometric_template_encoded_short", "rail_or_bus_ticket_number",
    "account_or_user_id_uuid", "loan_or_credit_account_number", "self_help_group_membership", "gene_variant_hgvs", "karyotype",
    "carrier_or_predisposition_status", "kinship_test_result", "family_history_condition", "sick_leave_or_work_incapacity",
    "disability_degree_or_care_level", "administrative_health_status", "special_needs_plan_or_accommodation", "sti_or_hiv_status",
    "abortion_or_miscarriage", "contraception_or_fertility_treatment", "gender_affirming_care", "care_directive_or_donor_status",
    "religious_membership",
)


def test_every_entity_type_of_waves_1_and_2_stands_where_a_document_holds_it():
    """Package doc-lists (wave 3 of build round 5). The packages of waves 1 and 2 put each new type on 1 to 3 document types; a class
    with few document types cannot reach its target (D41.3), and a type on one document type is always seen beside the same fields."""
    added = WAVE_2_TYPES + tuple(entity_id for entity_ids in NEW_TYPES.values() for entity_id in entity_ids)
    assert len(added) == len(set(added)) == 64 and set(added) <= set(taxonomy.ENTITY)
    listed = Counter(entity_id for document_type in taxonomy.DOCUMENT_TYPES if not document_type.id.endswith("_pdf_text") for entity_id in document_type.entity_types)
    few = {entity_id: listed[entity_id] for entity_id in added if listed[entity_id] < 3 and taxonomy.status(entity_id) != "planned"}
    assert not few, few
    # the tables of round 5 name types and document types that exist, each once
    for entity_id, documents in taxonomy._ALSO_LISTED_ROUND_5.items():
        assert entity_id in taxonomy.ENTITY and documents and len(set(documents)) == len(documents) and set(documents) <= set(taxonomy.DOCUMENT), entity_id
        assert set(documents) <= set(taxonomy._ALSO_LISTED[entity_id]) and len(set(taxonomy._ALSO_LISTED[entity_id])) == len(taxonomy._ALSO_LISTED[entity_id]), entity_id
        assert all(entity_id in taxonomy.DOCUMENT[document_id].entity_types for document_id in documents), entity_id
    # the core of a document type of a new class: the directive of an advance directive, a genetic result of a genetic report, the
    # incapacity or its diagnosis code of a sick note
    assert taxonomy.CORE_TYPES["health_advance_directive"] == ("care_directive_or_donor_status",)
    assert "care_directive_or_donor_status" in listed_by("health_advance_directive") and taxonomy.DOCUMENT["health_advance_directive"].layout == "form"
    genetic = {entity_type.id for entity_type in taxonomy.entity_types_of("GENETIC_DATA")}
    assert set(taxonomy.CORE_TYPES["health_genetic_report"]) <= genetic and len(taxonomy.CORE_TYPES["health_genetic_report"]) >= 6
    assert not genetic & set(taxonomy.MUST_HOLD["health_genetic_report"])  # no single type on every report: seven kinds of result share the reports
    assert taxonomy.CORE_TYPES["health_sick_note"] == ("sick_leave_or_work_incapacity", "diagnosis_code")
    # what the reviews of wave 2 named: the forms that ask for an official degree, the codes of a lab report and of a bill, the blood type
    for document_id in ("public_disabled_badge_application", "travel_transport_pass_application", "public_benefit_application", "health_care_plan"):
        assert "disability_degree_or_care_level" in listed_by(document_id), document_id
    assert "lab_or_billing_code" in listed_by("health_lab_report") & listed_by("health_patient_bill") & listed_by("insurance_explanation_of_benefits")
    assert "blood_type" in listed_by("health_lab_report") & listed_by("health_maternity_record") & listed_by("health_intake_form")
    assert {"genotype_or_rsid", "karyotype"} <= listed_by("research_biobank_manifest")
    assert "kinship_test_result" in listed_by("legal_judgment") & listed_by("immigration_caseworker_notes")
    # a hotel confirmation still holds no booking reference of a flight (review of round 3), and a booking of a table is no travel booking
    assert "flight_booking_reference" not in listed_by("travel_hotel_confirmation")
    assert not {entity_type.id for entity_type in taxonomy.entity_types_of("TRAVEL_BOOKING_REFERENCE")} & listed_by("travel_restaurant_reservation")


def test_the_types_with_a_count_of_their_own_are_on_enough_document_types():
    """Decision B4 of the lead at the second gate of wave 2: 300 long access codes, 150 phone numbers with an extension and 50 e-mail
    addresses in words per language in a set of 30,000. A document type holds 36 sheets at most (4 times the mean), so each type
    needs the document types for 1.5 times its count; an e-mail address stands in words in 3 of 10 values on a spoken layout."""
    listed = Counter(entity_id for document_type in taxonomy.DOCUMENT_TYPES for entity_id in document_type.entity_types)
    assert listed["access_code_long"] >= 20 and listed["phone_extension"] >= 14
    spoken = [document_type.id for document_type in taxonomy.DOCUMENT_TYPES if document_type.layout in contact.SPOKEN_LAYOUTS
              and {"email_address_personal", "email_address_work"} & set(document_type.entity_types)]
    assert len(spoken) >= 32, len(spoken)
    for document_id in ("insurance_claim_call", "payments_card_by_phone", "telecom_voicemail_transcription", "smart_home_voice_assistant_history"):
        assert "email_address_personal" in listed_by(document_id), document_id  # a caller spells the address
    for document_id in ("marketing_business_card", "workplace_out_of_office_reply", "telecom_voicemail_transcription", "tax_assessment_notice"):
        assert "phone_extension" in listed_by(document_id), document_id
    assert "access_code_long" in listed_by("logistics_courier_sms") & listed_by("tax_assessment_notice") & listed_by("payments_card_support_chat")


# Fix round of wave 3: the pairs (document type, entity type) of package doc-lists that the list review took out again, each with what
# the reviewer drew or read. A value that no document of that kind holds teaches a context that does not exist.
TAKEN_OUT_BY_THE_LIST_REVIEW_OF_WAVE_3 = (
    ("support_call_transcript", "biometric_enrolment_or_file_number"),  # 80 of 80 draws: the id of a voice enrolment; nobody reads it out in a call
    ("telecom_sim_swap_call", "biometric_enrolment_or_file_number"),
    ("health_operative_report", "treatment_code"),  # the maker gives only a German drug pack number (PZN), no code of an operation
    ("health_discharge_summary", "treatment_code"),
    ("health_operative_report", "tobacco_use"),  # 'smokes shisha at weekends': the history is in the assessment before the operation
    ("health_operative_report", "alcohol_use"),
    ("social_medical_crowdfunding_page", "gene_variant_hgvs"),  # an appeal names the gene or the disease, not 'HFE c.845G>A'
    ("legal_notarial_deed", "us_state_id_card_number"),  # a US notary notes the kind of identification, the number stays in the journal
    ("public_benefit_decision", "access_code_long"),  # a decision on a benefit carries no login code ('the second code 491.743.436')
)


def test_the_pairs_that_the_list_review_of_wave_3_took_out_stay_out():
    for document_id, entity_id in TAKEN_OUT_BY_THE_LIST_REVIEW_OF_WAVE_3:
        documents = [listing for listing in (document_id, f"{document_id}_pdf_text") if listing in taxonomy.DOCUMENT]  # the text of a PDF has the list of its document
        assert not any(entity_id in listed_by(listing) for listing in documents), (document_id, entity_id)
        assert document_id not in taxonomy._ALSO_LISTED.get(entity_id, ()), (document_id, entity_id)
    # the fingerprint file of the police and the stored template of a leak stay (the capacity of the class: the test of decision D41.3 above)
    assert "biometric_enrolment_or_file_number" in listed_by("police_booking_sheet") and "biometric_template_reference" in listed_by("security_incident_report")


# The numbers of the electoral register: one document type holds them, the register itself (a polling card is no document type).
ONLY_ON_THE_ELECTORAL_REGISTER = {"it_tessera_elettorale", "br_titulo_eleitor", "gb_electoral_roll_number", "us_voter_registration_number", "fr_nne"}


def test_every_type_of_a_class_with_a_floor_of_its_own_stands_on_three_document_types():
    """Review of wave 3: the vaccination status and the device or implant of a person (MEDICAL_PROCEDURE, types of label space v1) stood
    on 2 document types each, so the plan always showed them beside the same fields. Every type of a class of taxonomy.CLASS_FLOORS
    that a maker gives stands on 3 document types or more."""
    listed = Counter(entity_id for document_type in taxonomy.DOCUMENT_TYPES if not document_type.id.endswith("_pdf_text") for entity_id in document_type.entity_types)
    few = {entity_type.id: listed[entity_type.id] for label_class in taxonomy.CLASS_FLOORS for entity_type in taxonomy.entity_types_of(label_class)
           if entity_type.source != "annotator" and taxonomy.status(entity_type.id) != "planned" and listed[entity_type.id] < 3}
    assert set(few) <= ONLY_ON_THE_ELECTORAL_REGISTER, few
    assert {"health_triage_note", "hr_occupational_health", "health_vaccination_record"} <= {
        document_type.id for document_type in taxonomy.DOCUMENT_TYPES if "vaccination_status" in document_type.entity_types}
    assert {"health_discharge_summary", "health_nursing_handover", "health_operative_report"} <= {
        document_type.id for document_type in taxonomy.DOCUMENT_TYPES if "medical_device_or_implant" in document_type.entity_types}


def test_a_report_of_a_laboratory_or_of_an_imaging_study_always_holds_its_own_number():
    """Package health-ids split the number of a visit (S10): the accession, specimen, order and report numbers and the id of an imaging
    study have their own types. A report of a laboratory, of pathology or of genetics always holds the number of the report itself,
    a radiology report the number of its study; the number of the visit may stand beside it. Measured before the change on 805 complete
    drafts of a lab report: 66 held the number of the report."""
    report_number = {"health_lab_report": "order_accession_specimen_or_report_number", "health_genetic_report": "order_accession_specimen_or_report_number",
                     "health_pathology_report": "order_accession_specimen_or_report_number", "health_radiology_report": "imaging_study_identifier"}
    for document_id, entity_id in report_number.items():
        assert entity_id in taxonomy.MUST_HOLD[document_id] and "healthcare_visit_number" not in taxonomy.MUST_HOLD[document_id], document_id
        assert {entity_id, "healthcare_visit_number"} <= listed_by(document_id) and taxonomy.ENTITY[entity_id].label_class == "HEALTH_ID", document_id
    assert taxonomy.MUST_HOLD["health_lab_report"][:2] == ("lab_result_or_vital", "date_of_care_event")
    assert set(taxonomy.MUST_HOLD["health_radiology_report"]) >= {"procedure_or_surgery", "date_of_care_event"}
    assert "diagnosis_or_condition" in taxonomy.MUST_HOLD["health_pathology_report"]


def test_twins_and_what_a_bank_message_always_holds():
    """Proposal M10 and decision B15 of the lead. A ticket of a train or a coach has the order number of its purchase beside it, like the
    other booking references. An MT103 always holds the BIC; the name of the customer is one of its core types beside the accounts,
    because the name in list form cannot stand beside a name in parts (46% of the drafts were dropped). It also always holds the
    reference of the sender: field 20 is mandatory, and a writer that gets none writes one that no span covers (review of wave 3:
    16 of 76 MT103 sheets of a plan held no reference)."""
    assert taxonomy.LABELLED_TWINS["rail_or_bus_ticket_number"] == "order_invoice_ticket_number"
    travel = {entity_type.id for entity_type in taxonomy.entity_types_of("TRAVEL_BOOKING_REFERENCE")}
    assert travel == {entity_id for entity_id, twin in taxonomy.LABELLED_TWINS.items() if twin == "order_invoice_ticket_number"}
    assert set(taxonomy.TWINS) | set(taxonomy.LABELLED_TWINS) | set(taxonomy.LABELLED_TWINS.values()) <= set(taxonomy.ENTITY)
    assert all(taxonomy.ENTITY[entity_id].source == "sheet" for entity_id in (*taxonomy.TWINS, *taxonomy.LABELLED_TWINS))
    # proposal M10 (task 3 of package doc-lists, landed in the fix round of wave 3 with the labels of wide_sheets.TWIN_LABELS): the string
    # without a label beside the UUID of a user, a client secret, a key in one line, an encoded credential or template and a device serial
    assert set(taxonomy.TWINS) == {"access_code_long", "account_or_user_id_uuid", "oauth_client_secret", "pem_private_key_escaped_one_line",
                                   "basic_auth_encoded", "biometric_template_encoded_short", "medical_device_serial_or_udi"}
    assert taxonomy.TWINS["basic_auth_encoded"] == taxonomy.TWINS["biometric_template_encoded_short"] and len(set(taxonomy.TWINS.values())) == 6
    assert "request id" in taxonomy.TWINS["account_or_user_id_uuid"] and "client id" in taxonomy.TWINS["oauth_client_secret"]
    assert taxonomy.MUST_HOLD["banking_swift_mt103"] == ("bic_swift", "transaction_reference")
    assert taxonomy.ENTITY["transaction_reference"].label_class == "REFERENCE_NUMBER" and "person_name_listed_form" not in taxonomy.MUST_HOLD["banking_swift_mt103"]
    assert taxonomy.CORE_TYPES["banking_swift_mt103"][-1] == "person_name_listed_form" and "bank_account_de" in taxonomy.CORE_TYPES["banking_swift_mt103"]


def test_the_texts_of_a_long_access_code_name_its_twin_with_the_words_of_the_table():
    """Lead decision 14 of gate G3: the twin of a long access code is a batch, a lot or a form number (taxonomy.TWINS), no longer a
    "record or batch number". The class text of PIN_OR_CODE and the look-alikes and the notes of the entity type name the same thing
    with the same words, and no text of a class or of an entity type keeps the old name (review before gate G4: three texts did)."""
    kind, of_9_digits, _ = taxonomy.TWINS["access_code_long"].partition(" of 9 digits")
    code = taxonomy.ENTITY["access_code_long"]
    assert of_9_digits and kind == "batch, lot or form number"
    assert f"not a {kind} of the same length without a code cue (no label)" in taxonomy.CLASS["PIN_OR_CODE"].boundary
    assert f"{kind} (no label)" in code.lookalikes and f"holds a {kind} of 9 digits that has no label (TWINS)" in code.notes
    texts = {label_class.name: (label_class.definition, label_class.boundary) for label_class in taxonomy.CLASSES}
    texts |= {entity_type.id: (entity_type.name, *entity_type.formats, entity_type.check_rule, *entity_type.cues, *entity_type.lookalikes, entity_type.notes)
              for entity_type in taxonomy.ENTITY_TYPES}
    assert not [name for name, parts in texts.items() if any("record or batch" in part for part in parts)]


def test_variations_resolve():
    for variation in taxonomy.VARIATIONS:
        assert variation.stage in taxonomy.STAGES
        assert variation.evidence in ("any", "shape")
        assert variation.applies_to == taxonomy.EVERY_CLASS or set(variation.applies_to) <= set(taxonomy.CLASS), variation.id
    shape_classes = {entity_type.label_class for entity_type in taxonomy.ENTITY_TYPES if entity_type.evidence == "shape"}
    for variation in taxonomy.VARIATIONS:
        if variation.evidence == "shape" and variation.applies_to != taxonomy.EVERY_CLASS:
            assert set(variation.applies_to) <= shape_classes, variation.id


@pytest.mark.parametrize("country", taxonomy.COUNTRY_KEYS)
def test_every_country_has_its_own_formats(country):
    roles = taxonomy.COUNTRY_COVERAGE[country]
    assert tuple(roles) == taxonomy.COUNTRY_ROLES
    for role, entity_ids in roles.items():
        assert bool(entity_ids) != ((country, role) in taxonomy.COVERAGE_GAPS), (country, role)
        for entity_id in entity_ids:
            entity_type = taxonomy.ENTITY[entity_id]
            if entity_type.countries:
                assert country in entity_type.countries, f"{entity_id} is not a {country} format"
            else:
                assert any(taxonomy.format_names_country(form, country) for form in entity_type.formats), f"{entity_id} has no {country} format"
    assert set(taxonomy.COVERAGE_GAPS) <= {(key, role) for key in taxonomy.COUNTRY_KEYS for role in taxonomy.COUNTRY_ROLES}


def test_every_listed_country_has_a_format():
    for entity_type in taxonomy.ENTITY_TYPES:
        per_country = any(taxonomy.format_names_country(form, country) for form in entity_type.formats for country in taxonomy.COUNTRY_KEYS)
        if len(entity_type.countries) > 1 and per_country:
            missing = [country for country in entity_type.countries if not any(taxonomy.format_names_country(form, country) for form in entity_type.formats)]
            assert not missing, f"{entity_type.id} lists {missing} and gives no format for them"


def test_sampling_constants():
    # The sheet builder computes the floors with makers.serves(); this module gives the constants and the default mask.
    assert 0 < taxonomy.TYPE_FLOOR < taxonomy.CLASS_FLOOR_OTHER < taxonomy.CLASS_FLOOR_MASKED
    assert taxonomy.masked_by_default("PAYMENT_CARD") and not taxonomy.masked_by_default("AMOUNT") and taxonomy.masked_by_default("COMPANY_ID")
    # a floor of CLASS_FLOORS is above the floor that the tier of its class gives
    assert all(floor > (taxonomy.CLASS_FLOOR_MASKED if taxonomy.masked_by_default(name) else taxonomy.CLASS_FLOOR_OTHER) for name, floor in taxonomy.CLASS_FLOORS.items())


def test_lookup_helpers():
    assert taxonomy.legacy_label("card_security_code") == "FINANCIAL"  # nemotron and gretel_finance map cvv there
    assert taxonomy.legacy_label("postal_code_fr") == "ADDRESS"  # nemotron and openpii map a postcode there
    assert taxonomy.legacy_label("court_case_number") == "OTHER"  # tab maps CODE there
    assert taxonomy.legacy_label("mac_address") == "IP_ADDRESS" and taxonomy.legacy_label("cookie_or_tracking_id") == "OTHER"
    assert taxonomy.legacy_label("bic_swift") == "FINANCIAL" and taxonomy.legacy_label("es_dni") == "ID_NUMBER"
    assert {entity_type.id for entity_type in taxonomy.entity_types_for("QC")} >= {"qc_ramq", "ca_sin", "person_full_name"}
    assert "fr_nir" not in {entity_type.id for entity_type in taxonomy.entity_types_for("DE")}
    assert all(entity_type.label_class == "PHONE" for entity_type in taxonomy.entity_types_of("PHONE"))
    assert taxonomy.unverified()
    assert "banking_sepa_mandate" not in {document_type.id for document_type in taxonomy.document_types_for("US")}
    # a country without a sourced format of a type gets none (Brazil: the numbers of its courts are a type of their own). Package legal-dates
    # (wave 3 of round 5) gave France its own format and the countries of the EU the numbers of the EU courts.
    assert taxonomy.formats_for("court_case_number", "BR") == () and "br_cnj_case_number" in taxonomy.ENTITY
    assert any("C‑209/03" in form for form in taxonomy.formats_for("court_case_number", "FR"))
    assert taxonomy.formats_for("bank_branch_code", "AT") == ("AT Bankleitzahl, 5 digits: 32000",)
    # a sheet draws only from the list of its document type: a statute text names the body that made it and no company
    statute = {entity_type.id for entity_type in taxonomy.sheet_entity_types("legal_statute_text", "FR")}
    assert "public_body_name" in statute and "company_name" not in statute and statute <= set(taxonomy.DOCUMENT["legal_statute_text"].entity_types)


# ---------- second round: rows, rare layouts, documents without a person, one class and one entity type ----------

CELL_LAYOUTS = {"table", "csv", "json", "xml"}  # the layouts whose documents can hold a record set
STRUCTURED_LAYOUTS = CELL_LAYOUTS | {"form", "key_value", "config", "fixed_width", "payload"}


def test_rows_of_a_document_type():
    """The kind of rows is one of ROWS; a household and a document about one person or one account are tables or data files about persons."""
    by_rows = Counter(document_type.rows for document_type in taxonomy.DOCUMENT_TYPES)
    assert set(by_rows) == set(taxonomy.ROWS) and by_rows["family"] >= 2 and by_rows["one"] >= 30
    for document_type in taxonomy.DOCUMENT_TYPES:
        if document_type.rows != "persons":
            assert document_type.layout in CELL_LAYOUTS and not document_type.no_person, document_type.id
    assert taxonomy.DOCUMENT["family_budget_sheet"].rows == "family"  # a family budget sheet does not list four unrelated persons
    assert taxonomy.DOCUMENT["banking_statement"].rows == "one" and taxonomy.DOCUMENT["hr_staff_directory"].rows == "persons"


def test_every_layout_has_several_document_types_and_one_without_personal_data():
    """A layout with one document type cannot get 1.5% of the sheets (the cap of a document type is 4 times the mean). A form, a table
    or a file is not always about a person: each of these layouts has a document type without a person."""
    by_layout = Counter(document_type.layout for document_type in taxonomy.DOCUMENT_TYPES)
    assert min(by_layout.values()) >= 6, by_layout.most_common()[-4:]
    for layout in ("xml", "payload", "diff", "subtitle"):
        everywhere = [document_type for document_type in taxonomy.DOCUMENT_TYPES if document_type.layout == layout and not document_type.countries]
        assert len(everywhere) >= 5, layout
    without_person = Counter(document_type.layout for document_type in taxonomy.DOCUMENT_TYPES if document_type.no_person)
    assert all(without_person[layout] >= 2 for layout in STRUCTURED_LAYOUTS), without_person


def test_a_structured_document_without_a_person_lists_what_it_holds():
    """It takes no BACKGROUND type, so its list must fill a table (3 columns) or a form (the fewest values of the layout). The list reviews
    of round 3 left two files about goods with fewer types than that (TOO_SHORT): the readers found that a stock list or an article
    file holds no town, no country and no web address. The sampler gave no sheet of them. Round 4: a parts catalogue, a page of tax
    rates and a timetable lost the order number, the region and the country that the readers named; the sampler fills their tables
    with the columns of their kind that are not personal data (wide_sheets.PLAIN_COLUMNS). Step before gate G4: the article file is
    built with the numbers of its columns that have no label (wide_sheets.MESSAGE_NUMBERS); its list stays short."""
    too_short = set()
    for document_type in taxonomy.DOCUMENT_TYPES:
        if document_type.no_person and document_type.layout in STRUCTURED_LAYOUTS:
            for country in taxonomy.COUNTRY_KEYS:
                listed = [entity_id for entity_id in document_type.entity_types if taxonomy.status(entity_id) != "planned" and taxonomy.ENTITY[entity_id].source != "annotator"
                          and (not taxonomy.ENTITY[entity_id].countries or country in taxonomy.ENTITY[entity_id].countries)]
                least = 4 if document_type.layout in CELL_LAYOUTS else taxonomy.MIN_SHEET_VALUES.get(document_type.layout, 3)
                too_short |= {document_type.id} if len(listed) < least else set()
    assert too_short == TOO_SHORT


TOO_SHORT = {"pharmacy_stock_list", "retail_article_master_file", "automotive_parts_catalogue", "tax_guidance_page", "travel_timetable"}


def test_the_second_type_of_a_class_is_in_enough_document_types():
    """One entity type gave more than half of the values of its class when one document type listed the others (age_of_infant, gps_dms,
    geo_short_code). Card track data is rare by decision: it stands only in the documents about a leak of card data. The list reviews of
    round 3 left a clearance status, coordinates in degrees and a location code in fewer document types: a job application and a
    delivery note do not hold them."""
    listed = Counter(entity_id for document_type in taxonomy.DOCUMENT_TYPES for entity_id in document_type.entity_types)
    for entity_id in ("age_of_infant", "gender_identity", "immigration_status", "employment_status", "ipv6_address", "tracking_number", "meeting_id",
                      "email_role_mailbox", "bank_branch_code", "political_party_membership"):
        assert listed[entity_id] >= 9, (entity_id, listed[entity_id])
    assert listed["security_clearance_or_military_status"] >= 5 and listed["geo_short_code"] >= 5 and listed["gps_dms"] >= 3  # no location code in a family chat, none in call records (round 4)
    leaks = {document_type.id for document_type in taxonomy.DOCUMENT_TYPES if "card_track_data" in document_type.entity_types}
    assert leaks == {"payments_leaking_log", "security_dlp_alert"}  # the readers of round 3: a report about an incident quotes no track data


# ---------- third round: a document type lists all that its sheets hold ----------

def listed_by(document_type_id: str) -> set[str]:
    return set(taxonomy.DOCUMENT[document_type_id].entity_types)


def test_the_background_of_a_document_type_follows_its_domain_and_its_layout():
    """The pilot: a water bill named a federal court, a clinical note an airline, an SSH key paste a town. A BACKGROUND type is in the list
    of a document type only where a document of that domain and layout holds it. The district, the region and the country are no
    background (the lead's decision D11): pilot 2 held them on 46% of the forms and files about persons."""
    assert set(taxonomy.BACKGROUND_DOMAINS) == set(taxonomy.BACKGROUND) and not set(taxonomy.PLACE_PARTS) & set(taxonomy.BACKGROUND)
    assert all(set(domains) <= set(taxonomy.DOMAIN) for domains in taxonomy.BACKGROUND_DOMAINS.values())
    assert set(taxonomy.RUNNING_TEXT_LAYOUTS) < set(taxonomy.LAYOUTS)
    for document_type in taxonomy.DOCUMENT_TYPES:
        held = set(taxonomy._background_of(document_type, ()))  # what a document type holds without naming it, when it lists no address
        of_domain = {entity_id for entity_id, domains in taxonomy.BACKGROUND_DOMAINS.items() if not domains or document_type.domain in domains}
        running = document_type.layout in taxonomy.RUNNING_TEXT_LAYOUTS and document_type.id not in taxonomy.CARD_DOCUMENTS
        assert held == (set() if document_type.no_person else of_domain if running else {"date_event"}), document_type.id
        base = taxonomy.DOCUMENT.get(document_type.id.removesuffix("_pdf_text"), document_type)  # the text of a PDF holds what its document holds
        assert set(document_type.entity_types) == set(base.entity_types), document_type.id
        not_held = set(taxonomy._NOT_HELD.get(base.id, ()))  # the list reviews of round 3 took a background type out of some lists
        assert set(taxonomy._background_of(base, ())) - not_held <= set(base.entity_types) and not not_held & set(base.entity_types), document_type.id
        with_address = set(taxonomy._background_of(document_type, ("postal_address_full",)))
        places = document_type.no_person or document_type.layout in taxonomy.LINE_LAYOUTS  # no sentence about the home of a person in code or a log
        assert with_address == (held if places else held | {"city"}), document_type.id
    # running text of a health document: a date and a town, no court, no company, no web address
    assert listed_by("health_discharge_summary") & set(taxonomy.BACKGROUND) == {"date_event", "date_partial", "city"}
    assert "public_body_name" not in listed_by("utilities_energy_bill") | listed_by("utilities_energy_bill_pdf_text") | listed_by("devops_ssh_key_paste")
    # a short message, code and a log hold no background type but a date, and a date only where the review names what it is (D12)
    assert not listed_by("family_password_note") & set(taxonomy.BACKGROUND) and not listed_by("devops_ssh_key_paste") & set(taxonomy.BACKGROUND)
    assert "date_event" not in listed_by("software_env_file") | listed_by("health_hl7_message") | listed_by("banking_kyc_form")
    assert "date_event" in listed_by("legal_summons") & listed_by("retail_order_confirmation")
    # a form with the address of a person holds the town, and the parts of the place only when a list names them for it
    assert {"city", "date_event"} <= listed_by("telecom_sim_activation") and not set(taxonomy.PLACE_PARTS) & listed_by("telecom_sim_activation")
    assert set(taxonomy.PLACE_PARTS) <= listed_by("retail_customer_record") and {"region_or_state", "country"} <= listed_by("banking_kyc_form")
    assert not set(taxonomy.PLACE_PARTS) & (listed_by("travel_eticket") | listed_by("health_intake_form") | listed_by("hr_employment_contract"))
    assert not listed_by("police_crime_statistics") - set(taxonomy._MORE_VALUES["police_crime_statistics"])  # without a person: only what it names
    # a printed card, slip or label: what it names (the pilot plan: a court and a flight on the scan of an identity card)
    assert set(taxonomy.CARD_DOCUMENTS) <= set(taxonomy.DOCUMENT) and not listed_by("immigration_id_card_scan") & set(taxonomy.BACKGROUND)
    assert {"banking_cheque_image", "payments_card_receipt", "pharmacy_dispensing_label", "travel_boarding_pass"} <= set(taxonomy.CARD_DOCUMENTS)


def test_a_po_box_is_rare_and_stands_in_place_of_the_street_address():
    """The lead's decision D10. Plan of pilot 2: a PO box was 40.7% of the STREET_ADDRESS values and stood beside the street address of
    the same person in 14.8% of the documents, because every list with an address held it."""
    assert "po_box" not in taxonomy._ADDRESS and "po_box" in taxonomy.ONE_OF_GROUPS["street_address"]
    holders = {document_type.id for document_type in taxonomy.DOCUMENT_TYPES if "po_box" in document_type.entity_types}
    assert 15 <= len(holders) <= 40 and {"payments_invoice", "logistics_shipping_label"} <= holders
    assert "family_address_book" not in holders  # pilot 3: a PO box for each of seven family contacts
    assert not holders & {"banking_kyc_form", "pharmacy_prescription", "insurance_accident_statement", "recruitment_application_form", "health_intake_form"}
    for country in ("US", "FR", "DE"):
        exclusive = taxonomy.exclusive_types("payments_invoice", country)
        assert {"postal_address_full", "street_address_line", "address_unit"} <= exclusive["po_box"] and "po_box" in exclusive["postal_address_full"]


def test_the_lists_follow_the_reviews_of_round_3():
    """Pilot 2: a blind reader found a field of another domain in 25% of the documents, while 0 values stood outside the list of their
    document type: the lists themselves held the fields. Six readers went through every list (taxonomy._NOT_HELD)."""
    assert "ehic_card_number" not in listed_by("health_discharge_summary") | listed_by("pharmacy_prescription")
    assert "us_dea_number" in listed_by("pharmacy_prescription") and "us_dea_number" not in listed_by("health_discharge_summary")
    assert not {"at_bpk", "mrz_passport_td3"} & listed_by("banking_kyc_form")
    assert not {"security_clearance_or_military_status", "immigration_status"} & listed_by("recruitment_application_form")
    assert "medical_facility_name" not in listed_by("adtech_browser_history_export")  # no value of it was ever made there
    # the sheet readings of round 3: a cause of death on the order form of a funeral home, a court on the sign-in sheet of a food bank, an
    # order number in a recall letter and on a company registration form
    assert "cause_of_death" not in listed_by("family_funeral_order_form") and "public_body_name" not in listed_by("nonprofit_sign_in_sheet")
    assert "order_invoice_ticket_number" not in listed_by("automotive_recall_letter") | listed_by("company_registration_form")
    assert "medical_record_number" not in listed_by("health_vaccination_record") and "diagnosis_or_condition" not in listed_by("travel_insurance_certificate")
    for document_id, not_held in taxonomy._NOT_HELD.items():
        document_type = taxonomy.DOCUMENT[document_id]
        assert not_held and len(set(not_held)) == len(not_held) and not set(not_held) & set(document_type.entity_types), document_id
        assert not set(not_held) & set(taxonomy.CORE_TYPES.get(document_id, ())), document_id  # a removal never takes a core type
    for document_type in taxonomy.DOCUMENT_TYPES:  # a document type about persons still lists a type of a class that is masked by default
        masked = any(taxonomy.masked_by_default(taxonomy.ENTITY[entity_id].label_class) for entity_id in document_type.entity_types)
        assert masked or document_type.no_person or document_type.id == "payments_card_receipt", document_type.id
    assert 250 <= len(taxonomy._NOT_HELD) <= 300 and 650 <= sum(map(len, taxonomy._NOT_HELD.values())) <= 800


def test_every_document_type_has_a_scene_and_what_it_always_holds():
    """The lead's decision D14. Pilot 2: the role, the topic and the place came from the domain: "a debt collection office" issued an
    investor questionnaire, a driver log was about "the recipient of the parcel" (196 of 196 sheets), a witness statement about "the client"."""
    assert set(taxonomy.SCENE) == set(taxonomy.DOCUMENT)
    for document_type in taxonomy.DOCUMENT_TYPES:
        scene = taxonomy.SCENE[document_type.id]
        assert bool(scene.main_person) != document_type.no_person and scene.writer and scene.place and scene.topic.endswith("."), document_type.id
        assert not document_type.no_person or not scene.other_roles, document_type.id
        assert len(set(scene.other_roles)) == len(scene.other_roles) and scene.main_person not in scene.other_roles, document_type.id
    assert taxonomy.SCENE["logistics_driver_log"].main_person == "the driver" and taxonomy.SCENE["legal_witness_statement"].main_person == "the witness"
    assert "debt" not in taxonomy.SCENE["investment_suitability_questionnaire"].writer + taxonomy.SCENE["investment_remittance_form"].place
    for document_id, must_hold in taxonomy.MUST_HOLD.items():
        assert must_hold and len(set(must_hold)) == len(must_hold) and set(must_hold) <= listed_by(document_id), document_id
        assert all(taxonomy.ENTITY[entity_id].source != "annotator" and taxonomy.status(entity_id) != "planned" for entity_id in must_hold), document_id
    assert taxonomy.MUST_HOLD["travel_paxlst_message"][0] == "person_name_machine_syntax" and "url_public" in taxonomy.MUST_HOLD["marketing_form_post_body"]
    assert len(taxonomy.MUST_HOLD) >= 400


def test_lists_hold_no_field_of_another_kind_of_document():
    """Fields that the readers of the pilot found: a card code on a rental contract, an offence on a rental application and on a visa
    form, an access number of an identity card in a login message, a middle name in a runbook, a microchip number on an insurance form."""
    assert not {"card_security_code", "payment_card_number", "card_expiry_date"} & listed_by("travel_car_rental")
    assert "card_last_digits" in listed_by("travel_car_rental")
    assert not {"offence_or_charge", "conviction_or_sentence"} & (listed_by("real_estate_rental_application") | listed_by("immigration_visa_application"))
    assert "eid_card_access_number" not in listed_by("it_helpdesk_code_message") and "hostname_personal_device" not in listed_by("crypto_withdrawal_confirmation")
    assert "person_middle_name" not in listed_by("devops_runbook") | listed_by("payroll_payslip") and "person_middle_name" in listed_by("banking_kyc_form")
    assert "animal_microchip_number" not in listed_by("insurance_claim_form") | listed_by("real_estate_rental_application")
    assert not set(taxonomy._PERMIT) & listed_by("immigration_arrival_card")
    # found in the reading of the new plan: an account of another country in a passenger list, a payment handle in a message of a recruiter,
    # "unwaged" in a staff export, a law firm on a building permit, a court as a column of crime statistics, a JSON address in an XML file
    assert not {"iban_other_country", "phone_other_country", "postal_address_other_country"} & listed_by("travel_passenger_manifest")
    assert "payment_handle" not in listed_by("recruitment_sourcing_message") and "employment_status" not in listed_by("hr_master_data_export")
    assert not {"professional_firm_name", "professional_licence_generic"} & listed_by("public_building_permit_application")
    assert "public_body_name" not in listed_by("police_crime_statistics") and "address_structured_syntax" not in listed_by("banking_iso20022_file")
    assert "employment_status" not in listed_by("payroll_salary_certificate")  # "seeking a first job" beside a salary of an employer
    assert not set(taxonomy.PLACE_PARTS) & listed_by("software_source_fixture")  # "resident of Massachusetts" in source code
    # a foreigner who asks for a permit holds the passport of another country, not the passport of the country of the document
    for document_id in ("immigration_permit_application", "immigration_naturalisation_application", "immigration_right_to_work_check", "immigration_sponsorship_letter"):
        assert "passport_other_country" in listed_by(document_id) and not set(taxonomy._PASSPORT) & listed_by(document_id), document_id


def test_one_person_holds_one_number_of_a_role():
    """The pilot: an NHS number, a CHI number and an H&C number for one person; a driving licence, an identity card and a bPK on a SIM form;
    a phone, an address, an account and a passport of four other countries on one rental contract."""
    plan = taxonomy.exclusive_types("health_care_plan", "GB")
    assert {"gb_chi_number", "gb_hc_number"} <= plan["gb_nhs_number"] and "gb_nhs_number" not in plan["gb_nhs_number"]
    sim = taxonomy.exclusive_types("telecom_sim_activation", "AT")
    assert {"at_personalausweis_zmr", "at_bpk", "passport_at"} <= sim["driving_licence_at"]
    rental = taxonomy.exclusive_types("travel_car_rental", "MX")
    assert {"postal_address_other_country", "iban_other_country", "passport_other_country"} <= rental["phone_other_country"]
    # an identity check compares documents, a tax return names every tax number
    assert "passport_at" not in taxonomy.exclusive_types("banking_kyc_form", "AT").get("driving_licence_at", ())
    assert "de_steuernummer" in taxonomy.exclusive_types("payroll_payslip", "DE")["de_steuer_id"]
    assert "de_steuernummer" not in taxonomy.exclusive_types("tax_income_return", "DE").get("de_steuer_id", ())
    # numbers that real forms hold side by side
    assert "br_rg" not in taxonomy.exclusive_types("retail_loyalty_signup", "BR").get("br_cpf", ()) and "us_dea_number" not in plan.get("us_npi", ())
    for name, documents in taxonomy.SEVERAL_OF.items():
        assert name in taxonomy.ONE_OF_GROUPS or name in taxonomy.COUNTRY_ROLES, name
        assert set(documents) <= set(taxonomy.DOCUMENT)
    assert all(set(group) <= set(taxonomy.ENTITY) for group in taxonomy.ONE_OF_GROUPS.values())
    # a position and the name of a place of one person do not agree (the makers draw a position without the home): one or the other
    photo = taxonomy.exclusive_types("media_photo_metadata", "ES")
    assert {"city", "country", "postal_address_full"} <= photo["gps_dms"] and "gps_dms" in photo["city"] and "district_or_county" not in photo["city"]
    assert "professional_licence_generic" in taxonomy.exclusive_types("pharmacy_prescription", "CH_DE")["ch_zsr_number"]
    assert "gps_decimal_degrees" in photo["gps_dms"]  # one record has one position (a fleet record held two points 400 km apart)
    # a national or a foreigner: a French passport and identity card beside a residence permit and a number for foreigners (found in the reading)
    kyc = taxonomy.exclusive_types("banking_kyc_form", "FR")
    assert {"fr_numero_etranger", "passport_other_country", "identity_document_number_foreign"} <= kyc["passport_fr"] & kyc["fr_cni_number"]
    assert "passport_fr" in kyc["fr_numero_etranger"] and "fr_cni_number" not in kyc["passport_fr"]  # an identity check holds both documents of a national
    assert not set(taxonomy.CITIZEN_TYPES) & set(taxonomy.FOREIGNER_TYPES) and set(taxonomy.CITIZEN_TYPES) | set(taxonomy.FOREIGNER_TYPES) <= set(taxonomy.ENTITY)
    assert all(set(pair) <= set(taxonomy.ENTITY) for pair in taxonomy.HELD_TOGETHER)


def test_core_types_file_syntax_and_long_document_types():
    """A core type is in the list of its document type and has a sheet value; a machine syntax is a format of an entity type; a document
    type that is long by nature is running text."""
    for document_id, core in taxonomy.CORE_TYPES.items():
        assert core and set(core) <= listed_by(document_id), document_id
        assert any(taxonomy.ENTITY[entity_id].source != "annotator" and taxonomy.status(entity_id) != "planned" for entity_id in core), document_id
    assert set(taxonomy.CORE_TYPES["family_password_note"]) == {"wifi_key", "password_human_chosen", "pin_numeric"}
    assert taxonomy.CORE_TYPES["company_edi_order_message"] == ("order_invoice_ticket_number",)  # wide_pilot2: the writer invented the order number
    descriptions = {taxonomy.description_of(form) for entity_type in taxonomy.ENTITY_TYPES for form in entity_type.formats}
    assert all(set(syntaxes) <= descriptions for syntaxes in taxonomy.FILE_SYNTAX.values())
    names = {document_type.id for document_type in taxonomy.DOCUMENT_TYPES if "person_name_machine_syntax" in document_type.entity_types}
    assert names <= set(taxonomy.FILE_SYNTAX) and all(taxonomy.FILE_SYNTAX[document_id] for document_id in names)
    assert taxonomy.FILE_SYNTAX["health_hl7_message"] == ("HL7 v2",) and "HL7 v2" not in taxonomy.FILE_SYNTAX["travel_pnr_dump"]
    assert all(taxonomy.DOCUMENT[document_id].layout in taxonomy.RUNNING_TEXT_LAYOUTS for document_id in taxonomy.LONG_DOCUMENT_TYPES)
    assert 0.04 <= len(taxonomy.LONG_DOCUMENT_TYPES) / len(taxonomy.DOCUMENT_TYPES) <= 0.09


def test_a_log_and_a_payload_list_a_host_name():
    """The pilot: 6 of 13 rejected logs held a host name that the writer invented. A log lists a host name; a payload of a payment code, a
    barcode or a passenger message has no host."""
    hosts = {"hostname_internal_server", "hostname_personal_device", "domain_name"}
    without = {document_type.id for document_type in taxonomy.DOCUMENT_TYPES if document_type.layout in ("log", "payload") and not hosts & set(document_type.entity_types)}
    assert without == {"payments_pix_copia_e_cola", "payments_epc_qr_payload", "payments_swiss_qr_payload", "travel_paxlst_message", "logistics_barcode_payload",
                       "company_edi_order_message"}


def test_a_document_type_of_several_kinds_holds_one_of_them_and_a_small_firm_has_no_lei():
    """Reading of round 3: a party, a parish church and a quilters' guild in one "sermon, party programme or club rules" (16 of 18 sheets held
    two or three of the kinds); a LEI for a tiler, a car workshop and a chess club (20 of 20 company profiles and registration forms)."""
    kinds = {"religious_community_name", "union_or_party_name", "association_or_club_name"}
    assert set(taxonomy.ONE_KIND_OF["community_sermon_or_rules"]) == kinds <= listed_by("community_sermon_or_rules")
    exclusive = taxonomy.exclusive_types("community_sermon_or_rules", "GB")
    assert all(kinds - {kind} <= exclusive[kind] for kind in kinds)
    newsletter = taxonomy.exclusive_types("community_newsletter", "GB")  # a newsletter of a town names a club and a parish
    assert "religious_community_name" not in newsletter.get("association_or_club_name", frozenset())
    assert all(set(types) <= listed_by(document_id) for document_id, types in taxonomy.ONE_KIND_OF.items())
    for document_id in ("company_business_profile", "company_registration_form"):
        assert "lei" not in listed_by(document_id) and "company_name" in listed_by(document_id)
    assert "lei" in listed_by("banking_iso20022_file") and "lei" in listed_by("company_register_bulk_extract")


def test_one_person_holds_facts_of_two_special_categories_at_most_and_a_record_only_what_its_own_list_names():
    """The lead's decision D21, after pilot 3 (a field that does not belong in 22% of the documents of the second blind reader): the special
    categories are health, religion, ethnic origin, sexual life, politics or union, criminal record and the biometric id. A form, a
    key-value file, a table and a data file hold a type of them only when the own list of the document type names it: the wider tables
    (_MORE_VALUES, _ALSO_LISTED) add none."""
    assert taxonomy.special_category("diagnosis_code") == "health" and taxonomy.special_category("ethnic_origin") == "ethnic origin"
    assert taxonomy.special_category("biometric_template_reference") == "biometric id" and taxonomy.special_category("offence_or_charge") == "criminal record"
    assert not taxonomy.special_category("language_spoken") and not taxonomy.special_category("customer_number") and not taxonomy.special_category("city")
    assert len({taxonomy.special_category(entity_type.id) for entity_type in taxonomy.ENTITY_TYPES} - {""}) == 7
    added = {(document_id, entity_id) for entity_id, documents in taxonomy._ALSO_LISTED.items() for document_id in documents}
    added |= {(document_id, entity_id) for document_id, entity_ids in taxonomy._MORE_VALUES.items() for entity_id in entity_ids}
    on_records = [(document_id, entity_id) for document_id, entity_id in added
                  if taxonomy.special_category(entity_id) and taxonomy.DOCUMENT[document_id].layout in taxonomy.RECORD_LAYOUTS]
    assert added and not on_records
    assert taxonomy.MOST_SPECIAL_CATEGORIES == 2 and set(taxonomy.SEVERAL_CATEGORIES) <= set(taxonomy.DOCUMENT)
    # a statement to the police lists no party membership: only the review of the scene could add it, and it did not
    assert "political_party_membership" not in listed_by("police_recorded_statement")


def test_the_fields_that_the_readers_of_pilot_3_named_are_gone():
    """The blind readers and the sheet readers of round 3 named fields that such a document does not hold: an order number in a parts
    catalogue, a login and a cookie in each row of a browser history, an alias and an employer in a credit report, a second diagnosis
    on a death certificate, a crypto address in a game chat. Each left the list of its document type (_NOT_HELD_ROUND_4), and what
    defines the document stays or joined: the plate of a registration certificate, the number that a subscriber request asks about."""
    for document_id, entity_ids in taxonomy._NOT_HELD_ROUND_4.items():
        assert not set(entity_ids) & listed_by(document_id), document_id
    assert listed_by("automotive_parts_catalogue") == {"company_name", "url_public"}
    assert listed_by("adtech_browser_history_export") == {"url_with_person_identifier", "url_public", "datetime_timestamp"}
    assert {"cause_of_death", "date_of_death"} <= listed_by("public_death_certificate") and "diagnosis_or_condition" not in listed_by("public_death_certificate")
    assert not {"region_or_state", "country"} & (listed_by("tax_guidance_page") | listed_by("travel_timetable"))
    plates = {entity_type.id for entity_type in taxonomy.entity_types_of("VEHICLE_ID") if entity_type.id.startswith("plate_") and taxonomy.status(entity_type.id) != "planned"}
    assert len(plates) >= 14 and plates <= set(taxonomy.MUST_HOLD["public_vehicle_registration"])
    assert "ipv4_public" in taxonomy.CORE_TYPES["telecom_subscriber_request"] and "bank_account_de" in taxonomy.CORE_TYPES["banking_statement_pdf_text"]
    assert "health_patient_bill" not in taxonomy.SEVERAL_OF["health_cover"]  # one health number of the patient on a bill
    assert "person_full_name" in taxonomy.MUST_HOLD["support_identity_verification"]
    for document_id in ("logistics_telematics_record", "support_chatbot_log"):  # the records of one vehicle, the turns of one user
        assert taxonomy.DOCUMENT[document_id].rows == "one", document_id
    assert taxonomy.SCENE["retail_store_receipt"].main_person == "the customer who pays"  # the card of a receipt is the card of the customer
    assert "witness" not in taxonomy.SCENE["legal_hearing_captions"].main_person  # the charge of the captions is the charge of the defendant


def test_a_record_is_about_one_kind_of_vehicle_and_a_bill_names_its_issuer():
    """Pilot 3: a boat insurance with an aircraft registration, a car plate and a VIN. And the lead's decision D27: a bill and a report
    name who issues them, so the document types whose list held no organisation got the type whose pool holds such issuers."""
    exclusive = taxonomy.exclusive_types("insurance_policy_schedule", "FR")
    assert {"plate_fr", "vin"} <= exclusive["aircraft_or_boat_registration"] and "aircraft_or_boat_registration" in exclusive["vin"]
    assert "vin" not in exclusive["plate_fr"]  # the plate and the chassis number of one car stand side by side
    for document_id, entity_id in taxonomy.ISSUERS.items():
        assert taxonomy.ENTITY[entity_id].label_class == "ORGANIZATION" and entity_id in listed_by(document_id), document_id
    assert "company_name" in listed_by("utilities_energy_bill_pdf_text")


def test_the_lists_of_round_4_hold_no_field_that_the_sheet_reader_found():
    """The reading of 60 sheets by a fresh reader (results/logs/wide_fix4/sheet-reader-1, pattern P3): a nickname on a background check, a
    list of defaulters on a rental application, an order number per settlement batch, a bare domain beside the link of a product."""
    for document, entity_ids in (("hr_background_check", ("person_alias_nickname",)),
                                 ("real_estate_rental_application", ("payment_default_status", "us_immigration_number")),
                                 ("payments_settlement_report", ("order_invoice_ticket_number",)), ("retail_product_api_response", ("domain_name",))):
        assert not set(entity_ids) & set(taxonomy.DOCUMENT[document].entity_types), document
    # a list of the names of the people who came: a sheet of it always names a person
    assert taxonomy.MUST_HOLD["nonprofit_sign_in_sheet"] == ("person_full_name",) and "person_full_name" in taxonomy.DOCUMENT["nonprofit_sign_in_sheet"].entity_types


def test_fields_that_the_second_sheet_reader_of_round_4_named_are_not_listed():
    """Sheet reading of round 4 (results/logs/wide_fix4/sheet-reader-2/notes.json): a plus code as a column of call records (15 of 17 such
    sheets of a plan: an operator stores the cell, not a plus code) and a link-local IPv6 address of the registrant in a WHOIS record."""
    assert "geo_short_code" not in listed_by("telecom_call_detail_records") and {"imsi", "imei", "datetime_timestamp"} <= listed_by("telecom_call_detail_records")
    assert "ipv6_address" not in listed_by("security_whois_record") and "domain_name" in listed_by("security_whois_record")


# ---------- gate G3 of build round 5, package lists-2: the list side of the decisions of the lead ----------

# Decision 8 (failure 6 of the gate): on the fixture of tests/test_wide_sheets.py a birth date was the only date of 118 of 520 sheets
# with a birth date (bound 20%), 114 of them on document types whose list held no date of the DATE family. Document type -> the named
# date that the real document holds (never the generic date_event, which the list review of round 3 took out of these lists).
NAMED_DATE = {
    "health_intake_form": "date_of_care_event",  # the appointment or the admission that the form is filled in for
    "gambling_account_kyc": "date_of_issue_or_expiry",  # an identity check notes when the document was issued and when it ends
    "public_id_application": "date_of_issue_or_expiry",  # the application for a new card or passport asks for the dates of the old one
    "banking_loan_application": "date_of_employment",  # "employed since"
    "health_fhir_bundle": "datetime_timestamp",  # meta.lastUpdated of a resource, the period of an Encounter
    "software_xml_message": "datetime_timestamp",  # the time stamp of a SOAP header
    "police_custody_record": "datetime_timestamp",  # every entry of a custody log has its time
}
# The document types that still list a birth date and no other date, each with the reason. Three kinds:
_NO_MAKER = "the real document holds the date, and the maker cannot write it there yet: "
_OWN_DAY = "its only other date is the day of the form, of the signature or of the event: the generic date, which the writer writes"
NO_NAMED_DATE = {
    "pharmacy_prescription": _NO_MAKER + "the day of issue; date_of_issue_or_expiry gives the days of the identity document of the person, "
                                         "because the list holds national numbers that are health numbers (contact._shows_identity_document)",
    "payroll_social_declaration": _NO_MAKER + "the first day of the job; date_of_employment has a form in digits for fr and de only, and a "
                                              "record set takes no written date: 7 of 11 sheets of a plan listed the date and held none",
    "marketing_vcard": _NO_MAKER + "REV; the file has no tag for a time stamp (registry_finance.FILE_TAGS) and one of four ISO forms is no vCard form",
    "health_hl7_message": _NO_MAKER + "MSH-7 and PV1-44; the file has no tag for it and no maker writes YYYYMMDDHHMMSS",
    # measured on drafts of the four with the time stamp listed: 16 of 56 values were the stamp of a web server log or of syslog
    **dict.fromkeys(("software_source_fixture", "software_notebook_cell", "software_sql_query_with_literals", "software_fixture_diff"),
                    _NO_MAKER + "created_at of a row; in the lines of code and of a diff the maker of the time stamp also gives the stamps of a log line"),
    **dict.fromkeys(("insurance_beneficiary_form", "tax_residency_certificate", "public_census_form", "education_class_roster", "education_exam_results",
                     "retail_loyalty_signup", "gaming_parental_consent", "research_consent_form", "community_match_sheet", "family_birth_announcement",
                     "family_address_book", "health_advance_directive", "investment_suitability_questionnaire"), _OWN_DAY),
}


def test_a_document_type_with_a_birth_date_lists_a_named_date_where_the_real_document_holds_one():
    other_dates = set(taxonomy.FAMILIES["DATE"])
    for document_id, entity_id in NAMED_DATE.items():
        assert entity_id in listed_by(document_id) and entity_id != "date_event", document_id
        assert taxonomy.ENTITY[entity_id].label_class in other_dates and taxonomy.ENTITY[entity_id].source == "sheet", document_id
        assert "date_event" not in listed_by(document_id), document_id  # the review of round 3 stays
    only_a_birth_date = {document_type.id for document_type in taxonomy.DOCUMENT_TYPES
                         if "DATE_OF_BIRTH" in classes_listed_by(document_type.id) and not classes_listed_by(document_type.id) & other_dates}
    assert only_a_birth_date == set(NO_NAMED_DATE), sorted(only_a_birth_date ^ set(NO_NAMED_DATE))
    assert not set(NAMED_DATE) & set(NO_NAMED_DATE) and all(NO_NAMED_DATE.values())


def classes_listed_by(document_type_id: str) -> set[str]:
    return {taxonomy.ENTITY[entity_id].label_class for entity_id in taxonomy.DOCUMENT[document_type_id].entity_types}


def test_the_scan_of_a_visa_page_always_holds_the_number_of_the_visa():
    """Decision 11 of the lead at gate G3: the page is the visa. Measured before on drafts of the nine Schengen country keys, which serve
    the number: 56 of 498 complete drafts that started with another type held it; after, 493 of 493."""
    page = "immigration_visa_page_scan"
    assert taxonomy.MUST_HOLD[page] == ("passport_other_country", "nationality_or_citizenship", "date_of_issue_or_expiry", "visa_number")
    assert taxonomy.ENTITY["visa_number"].label_class == "RESIDENCE_PERMIT" and "visa_number" in listed_by(page)
    assert taxonomy.CORE_TYPES[page] == ("mrz_td2_or_visa",)  # the zone stays the core of the scan


def test_a_document_of_a_pharmacy_lists_no_number_of_a_visit_and_an_argentine_form_holds_the_dni_beside_the_affiliate_number():
    """Backlog of package health-ids (wave 3). The number of a visit is the number of an encounter in a hospital or a practice: a
    prescription, a label, a refill chat and a request for a prior authorisation hold the number of the prescription or of the
    authorisation in its place (the maker gave no value there: government.KIND_DOCUMENTS). And a PAMI prescription shows the DNI and the
    number of the affiliate side by side; both are a health cover in Argentina, so the group kept them apart."""
    for document_id in ("pharmacy_prescription", "pharmacy_dispensing_label", "pharmacy_refill_chat", "pharmacy_prior_authorisation"):
        assert "healthcare_visit_number" not in listed_by(document_id) and "prescription_number" in listed_by(document_id), document_id
    assert "health_authorisation_or_referral_number" in listed_by("pharmacy_prior_authorisation")
    assert not any(document_type.domain == "pharmacy" and "healthcare_visit_number" in document_type.entity_types for document_type in taxonomy.DOCUMENT_TYPES)
    assert {"health_radiology_report", "health_lab_report", "health_genetic_report", "health_pathology_report"} == {
        document_type.id for document_type in taxonomy.DOCUMENT_TYPES if "healthcare_visit_number" in document_type.entity_types}
    assert ("ar_dni", "ar_obra_social_affiliate_number") in taxonomy.HELD_TOGETHER
    assert all(first in taxonomy.ENTITY and second in taxonomy.ENTITY and first != second for first, second in taxonomy.HELD_TOGETHER)
    for document_id in ("pharmacy_prescription", "health_lab_report", "health_patient_bill"):
        exclusive = taxonomy.exclusive_types(document_id, "AR")
        assert {"ar_dni", "ar_obra_social_affiliate_number"} <= listed_by(document_id), document_id
        assert "ar_obra_social_affiliate_number" not in exclusive["ar_dni"] and "ar_dni" not in exclusive["ar_obra_social_affiliate_number"], document_id
        # the affiliate number still stands in place of the number of another insurer
        assert "health_insurance_member_number" in exclusive["ar_obra_social_affiliate_number"], document_id


def test_the_number_of_a_donor_register_is_never_the_only_health_number_of_a_list():
    """Fix round before gate G4 (backlog of engineer a of package sampler-2). The number of a donor register or of a transplant waiting
    list is a rare type (wide_sheets.RARE_TYPE_SHARE: 2% of the HEALTH_ID values of a language). That share holds for the class of a
    language, not for one document type: on an advance directive the number was the only health number of the list, so every such
    sheet took it while the class had room (42 of 42 advance directives of a plan of 30,000 sheets; 4 of 6 in a plan of 3,600, which
    were 4 of its 10 donor numbers). A real directive states the wish about organ donation in words (care_directive_or_donor_status,
    its core type) and shows no number of a register. The number stands where other health numbers stand, as the generic health
    number of another country does since the review of wave 3: the summary of a stay, the letter of a referral, and in the place of
    the directive the report of an operation (the report of a transplant names the number of the patient on the waiting list)."""
    donor, directive = "donor_or_transplant_registry_number", "health_advance_directive"
    assert not {entity_id for entity_id in listed_by(directive) if taxonomy.ENTITY[entity_id].label_class == "HEALTH_ID"}
    assert taxonomy.CORE_TYPES[directive] == ("care_directive_or_donor_status",) and "care_directive_or_donor_status" in listed_by(directive)
    holders = {document_type.id for document_type in taxonomy.DOCUMENT_TYPES if donor in document_type.entity_types and not document_type.id.endswith("_pdf_text")}
    assert holders == {"health_discharge_summary", "health_referral_letter", "health_operative_report"}
    for document_id in holders:  # two more health numbers that every country serves
        others = [entity_id for entity_id in listed_by(document_id) - {donor}
                  if taxonomy.ENTITY[entity_id].label_class == "HEALTH_ID" and taxonomy.ENTITY[entity_id].countries == taxonomy.ALL]
        assert len(others) >= 2, (document_id, others)


# ---------- batch 5 (after pilot 5): items M1, M2, M5, S1, S2, S12 of package taxonomy ----------

SWIFT_HEADER_NOTE = ("The message starts with the line that the sheet gives whole (its text starts with {1:F01): copy it as the first line, then {4: opens the "
                     "tagged fields. Write no other {1:, {2: or {3: group, and no bank code in a first line of your own.")
# Item 4 of the final step took the words "every other :61: line ends after its own reference" out of the sentence of M2: the sheet gives
# no own reference per movement, and the sentence OWNER_REFERENCE_NOTE (below) now says what stands there.
ONE_BANK_REFERENCE_NOTE = ("'//' and a reference of the bank stand only on the :61: line that takes the bank reference of the sheet, and no line has '//' when "
                           "the sheet gives no bank reference.")
OWNER_REFERENCE_NOTE = ("The reference right after the transaction code of a :61: line is NONREF, unless the sheet gives a reference for that line: never copy a "
                        "value of :20: or :86: there, and never make a reference up.")
# The words that start a span of another end than the record term: a negation or a verb (item M5).
NOT_THE_TERM = re.compile(r"(?i)^(?:no|not|never|none|sin|sem|sans|senza|ohne|kein|keine|keinen|aucun|aucune|nessun|nessuna|nessuno|ningún|ninguna|nenhum|nenhuma|non|"
                          r"nunca|jamais|mai|nie|has|have|had|was|is|été|sido|wurde|posee|tiene|consta)\b")


def class_text(name: str) -> str:
    return f"{taxonomy.CLASS[name].definition} {taxonomy.CLASS[name].boundary}"


def test_a_swift_message_starts_with_the_header_line_of_the_sheet():
    """Item M1 (design note of batch 5, section 1). The sheet asked for the basic header and gave no bank code for it: 39 of 42 rejects of the
    MT103 and MT940 sheets of pilot 5. The sheet now gives the line of blocks 1 and 2 whole, and the notes of both document types start with
    the sentence that tells the writer to copy it. The sentence is not word for word that of the design note: it names no 'header' and no
    'block', which are words of wide_sheets.LOOKALIKE_WORDS (tests/test_joint_taxonomy.py)."""
    for document_id in ("banking_swift_mt103", "banking_mt940_statement"):
        assert taxonomy.DOCUMENT[document_id].notes.startswith(f"{SWIFT_HEADER_NOTE} Tagged fields"), document_id
    assert sum(SWIFT_HEADER_NOTE in document_type.notes for document_type in taxonomy.DOCUMENT_TYPES) == 2


def test_a_statement_writes_the_bank_reference_on_one_line_only():
    """Item M2. The notes of the MT940 showed '//' and a reference of the bank on every :61: line, and the sheet gives one such reference:
    8 of 24 texts of pilot 5 invented a second one (4 of the 4 that reached the reviewer were rejected)."""
    notes = taxonomy.DOCUMENT["banking_mt940_statement"].notes
    assert "then // and the reference of the bank" not in notes and "a transaction code such as NTRF, a reference) and a :86: line" in notes
    assert f":62F: closing balance. {ONE_BANK_REFERENCE_NOTE} {OWNER_REFERENCE_NOTE} An account string is BANK_ACCOUNT" in notes
    assert notes.count("//") == 2  # both in the sentence of M2


def test_a_criminal_record_has_one_end_rule_in_the_class_text_and_in_the_examples():
    """Item M5 (lead ruling of pilot 5: agreement 0.792, three rules with three ends for one case). One end rule for every record
    statement, stated or denied: the span is the record or offence term. No text of the taxonomy that the find prompt prints shows another
    end: not the class text, not the format examples of the types of the class, not rule (2) of the sensitive classes."""
    definition = taxonomy.CLASS["CRIMINAL_RECORD"].definition
    assert "also the status 'no convictions'" not in definition and "the span is condamné" not in definition
    assert ("One end rule for every record statement, stated or denied: the span is the record or offence term with its own adjectives, and the "
            "negation, the verb, the time words (previos, anteriores) and a field name that is not the term stay outside (n'a jamais été [condamné]; "
            f"no [convictions]; keine [Vorstrafen]; sin [antecedentes penales] previos), {LICENCE_FIELD}. A record that the text says is empty keeps its "
            "span, on the term alone ([casier judiciaire] : néant).") in definition  # LICENCE_FIELD: the one exception, item 8 of the final step
    # the two more sentences of the ruling: a full sentence against its first part, and a measure that is only proposed or named
    assert definition.endswith("A sentence is one span with all its parts where they stand together, not its first part alone ([three years' imprisonment, 18 "
                               "months of it suspended]). A measure is a span also where the text only proposes it or names it in passing (the report recommends "
                               "a [community order]).")
    formats = taxonomy.ENTITY["conviction_or_sentence"].formats
    assert "fr: [casier judiciaire] : néant" in formats and "es: sin [antecedentes penales]" in formats
    assert "fr: [casier judiciaire : néant]" not in formats and "es: [sin antecedentes penales]" not in formats
    assert "labelled on its term (convictions)" in taxonomy.ENTITY["conviction_or_sentence"].notes
    spans = [span for entity_type in taxonomy.entity_types_of("CRIMINAL_RECORD") for form in entity_type.formats for span in taxonomy.spans_of(form)]
    spans += re.findall(r"\[([^\[\]]+)\]", class_text("CRIMINAL_RECORD"))
    assert len(spans) >= 45 and "casier judiciaire" in spans and "antecedentes penales" in spans and "convictions" in spans
    assert not [span for span in spans if NOT_THE_TERM.search(span)]
    # a span with its field name: only the two fields of the one exception (way a, item 8 of the final step)
    assert [span for span in spans if ":" in span] == ["Punkte in Flensburg: 5", "Permis de conduire : suspendu 6 mois"]
    sensitive = " ".join(taxonomy.__doc__.split()).partition("- Sensitive classes.")[2].partition("- Values are fictional.")[0]
    assert "as one span (Allergies: none); where the word stands alone in its line or its table cell, it has no label." in sensitive
    assert ("A criminal record is the exception, stated or denied: the span is the record or offence term alone, and the negation, the verb and the "
            "empty word stay outside (no convictions: the span is convictions; casier judiciaire : néant: the span is casier judiciaire; Vorstrafen: "
            "keine: the span is Vorstrafen).") in sensitive
    assert "as one span (casier judiciaire : néant" not in sensitive


def test_the_span_of_a_blood_type_is_the_value_alone_in_the_class_text():
    """Item S1 (lead ruling of pilot 5). The find prompt and the format of blood_type put the span on the value alone; the class text wrote
    'blood type A+' beside 'One span over the name of the test, the value and the unit', and it was the only text of the blind readers (4
    flags of 4 spans that are right)."""
    definition = taxonomy.CLASS["MEDICAL_TEST_RESULT"].definition
    assert "blood type A+)" not in definition and "(HbA1c 8.1 %; TA 140/90; BMI 31,4; PHQ-9 score 17)." in definition
    assert "One span over the name of the test, the value and the unit when they stand together." in definition
    assert definition.endswith("The blood type is the one exception: the span is the value alone, and the cue word stays outside the span (blood type [A+]; "
                               "Blutgruppe: [0 negativ]).")
    assert set(taxonomy.spans_of("with a sign: blood type [A+]")) == {"A+"} and "with a sign: blood type [A+]" in taxonomy.ENTITY["blood_type"].formats


def test_a_sequence_number_has_no_label_and_a_ticket_number_keeps_its_hash_sign():
    """Items S2 and S12 (lead rulings of pilot 5). A sequence or record number of a file or a table is a counter: no label (19 of 47
    settlement sheets were rejected for the plain column 'Seq. no.'). A '#' that is printed in front of a ticket number is part of the
    number, as the format 'ticket: #482913' shows (the flag on '#5298735' was not right)."""
    reference = taxonomy.CLASS["REFERENCE_NUMBER"]
    assert "A sequence or record number of a file or a table (Seq. no. 000412) is a counter and has no label." in reference.boundary
    assert reference.definition.endswith("A '#' printed in front of a ticket number is part of the number and is inside the span (ticket #482913: the span "
                                         "is #482913).")
    assert "ticket: #482913" in taxonomy.ENTITY["order_invoice_ticket_number"].formats and taxonomy.spans_of("ticket: #482913") == ("#482913",)


def test_an_orcid_written_as_a_link_keeps_the_class_of_the_number_scheme():
    """Item S12, conflict 1 (blind read of pilot 5: 2 spans flagged as PROFILE_URL). The format 'as URL' of orcid_id is the whole link with
    the class PROFESSIONAL_LICENCE; the class text of PROFILE_URL ('URL that points to one person') said nothing about it. The class
    follows the number scheme: the class text, the type and the look-alike line now say the same."""
    orcid = taxonomy.ENTITY["orcid_id"]
    assert orcid.label_class == "PROFESSIONAL_LICENCE" and taxonomy.spans_of("as URL: https://orcid.org/0000-0003-5722-7508") == ("https://orcid.org/0000-0003-5722-7508",)
    assert "as URL: https://orcid.org/0000-0003-5722-7508" in orcid.formats and "not PROFILE_URL" in orcid.notes
    assert ("The ORCID iD of a researcher is in this class in both forms, the 16 characters and the link (https://orcid.org/0000-0003-5722-7508: one "
            "span over the whole link): the class follows the number scheme.") in taxonomy.CLASS["PROFESSIONAL_LICENCE"].definition
    assert "Not an ORCID iD written as a link (https://orcid.org/0000-0003-5722-7508 is PROFESSIONAL_LICENCE: the number scheme decides)." in taxonomy.CLASS["PROFILE_URL"].boundary
    assert "an ORCID link (orcid_id: PROFESSIONAL_LICENCE)" in taxonomy.ENTITY["social_profile_url"].lookalikes


def test_a_supply_label_in_a_country_without_a_supply_point_code_names_the_account_number():
    """Item S12, conflict 2 (blind read: 'N.º de suministro: 46412425657' of an Argentine bill, CUSTOMER_ID, flagged as PROPERTY_ID).
    Argentina has no national supply-point code (COVERAGE_GAPS): the number is the account number of the utility. The class follows the
    number scheme, never the cue word: both class texts, the type and the text of the gap now say so."""
    assert ("AR", "supply_point") in taxonomy.COVERAGE_GAPS and "CUSTOMER_ID also under a supply label (N.º de suministro)" in taxonomy.COVERAGE_GAPS["AR", "supply_point"]
    account = taxonomy.ENTITY["utility_or_telecom_account_number"]
    assert account.label_class == "CUSTOMER_ID" and "n.º de suministro" in account.cues[0] and "national supply-point codes (PROPERTY_ID)" in account.lookalikes[0]
    assert ("The account or service number of a utility is CUSTOMER_ID also under a supply label (N.º de suministro) in a country with no national "
            "supply-point code.") in taxonomy.CLASS["CUSTOMER_ID"].definition
    assert "the national code of an energy supply point (CUPS, PDL, POD, MPAN)" in taxonomy.CLASS["PROPERTY_ID"].definition
    assert ("In a country with no national supply-point code, the number under a supply label (N.º de suministro) is the account or service number of "
            "the utility (CUSTOMER_ID): the class follows the number scheme, never the cue word.") in taxonomy.CLASS["PROPERTY_ID"].boundary


def test_a_letter_code_in_the_region_slot_of_an_address_is_a_region_in_every_text():
    """Item S12, conflict 3 (blind read: 'RN' in 'ADR;TYPE=home:;;Via San Pietro, 49/A;Rimini;RN;47921;Italia', LOCATION, ruled wrong class).
    Three texts said REGION_OR_COUNTRY for the code in the region slot (the split-field rule, the notes of address_structured_syntax, the
    example '24121 Bergamo BG' of POSTAL_CODE); the class text of LOCATION and the notes of the code type said the other. One rule now:
    the slot decides the class of a letter code, also for the province code of an Italian address. This replaces decision 12 of gate G3
    in the texts; the maker follows in package makers (tests/test_joint_taxonomy.py)."""
    assert ("The letter code in the region field or the region slot of an address is REGION_OR_COUNTRY too, also where it names a unit below the "
            "first level (the province code of an Italian address: Rimini;RN;47921).") in taxonomy.CLASS["LOCATION"].boundary
    region = taxonomy.CLASS["REGION_OR_COUNTRY"]
    assert ("also their codes in the region or country field of an address (QC, NSW, FRA), and the letter code that an address writes in its region "
            "field or slot for a unit below the first level (the province code of an Italian address: RN, BG).") in region.definition
    assert "The one exception is the letter code in the region field or slot of an address (RN in 47921 Rimini RN): the slot decides." in region.boundary
    assert "REGION_OR_COUNTRY on the state or the province code" in taxonomy.CLASS["POSTAL_CODE"].boundary
    assert "the region and country fields are REGION_OR_COUNTRY" in taxonomy.ENTITY["address_structured_syntax"].notes
    notes = taxonomy.ENTITY["region_or_country_code_in_address_field"].notes
    assert "is not made" not in notes and "The province code of an Italian address (RN, BG) has this type too" in notes


def test_a_denied_conviction_stands_only_under_the_one_end_rule():
    """Item M5 (review of batch 5). Rule (2) of the sensitive classes listed 'no convictions' beside 'the span is the term or the status
    phrase', two sentences before the exception for a criminal record, and the writer variation said the same with no exception. The
    list of rule (2) holds no record status now, and the variation names the exception."""
    sensitive = " ".join(taxonomy.__doc__.split()).partition("- Sensitive classes.")[2].partition("- Values are fictional.")[0]
    assert ("(denies chest pain, HIV negative, rule out pneumonia): the span is the term or the status phrase, never the negation word "
            "alone.") in sensitive
    assert sensitive.count("no convictions") == 1 and "(no convictions: the span is convictions;" in sensitive
    variation = taxonomy.VARIATION["sensitive_term_denied_or_of_relative"].description
    assert "'no convictions'" in variation  # the writer still writes a record that the text denies
    assert variation.endswith("Labelled; the span is the term or the status phrase, and for a criminal record the record or offence term alone.")


def test_a_job_noun_in_full_right_before_a_name_is_a_job_in_the_class_text():
    """Item M6 (backlog of package annotator). The find prompt labels a job noun written in full right before a name (der [Generalanwalt]
    Jonas Brandt) and no short title or form of address (Dr., Prof.). The class text named only the job after the name and said 'not a
    title before a name': a reader who has the class texts alone could rule the new spans wrong."""
    occupation = taxonomy.CLASS["OCCUPATION"]
    assert ("in apposition to a name (Anna Keller, Sachbearbeiterin), written in full right before a name, also in a heading in capitals (der "
            "Generalanwalt Jonas Brandt; OPINION OF ADVOCATE GENERAL BELL), after a verb of being or working") in occupation.definition
    assert f"a short title or a form of address before a name {SHORT_TITLES}" in occupation.boundary
    assert ", a title before a name" not in occupation.boundary


# ---------- final step (after pilot 5b): items 4, 5 and 8 of package taxonomy ----------

FOP_NOTE = "The FOP line holds the form of payment of the sheet, copied whole, and ends there: nothing follows it on its line."
# Item 8, P1: the two lists of the rule for a title before a name. The find prompt holds each at three places (tests/test_joint_taxonomy.py).
SHORT_TITLES = "(Dr., Prof., Me, Ing., Avv., Herr, Mme, Sr.)"
FULL_TITLES = "Doctor, Professor and Maître"
LICENCE_FIELD = ("except a field of licence points or of a driving ban with a count or a length, which is one span with its field name ([Punkte in "
                 "Flensburg: 5]; [Permis de conduire : suspendu 6 mois])")
COURT_OF_A_CITATION = ("The court in the citation of a decision has no label, also the one supreme court of a country (BGH, Urteil vom 12. März 2019; "
                       "Cass. 1re civ., 12 mars 2019).")


def test_the_owner_reference_of_a_statement_line_is_nonref():
    """Item 4 (pilot 5b: 10 of 10 rejects of the MT940 sheets sit on the reference right after the transaction code of a :61: line: 6 texts
    copied a labelled value of the sheet there, 4 made a reference up). The note said 'every other :61: line ends after its own
    reference', and the sheet gives no own reference per movement. It now names the value of the field: NONREF."""
    notes = taxonomy.DOCUMENT["banking_mt940_statement"].notes
    assert "ends after its own reference" not in notes
    assert f"{ONE_BANK_REFERENCE_NOTE} {OWNER_REFERENCE_NOTE} An account string" in notes
    assert [document_type.id for document_type in taxonomy.DOCUMENT_TYPES if "NONREF" in document_type.notes] == ["banking_mt940_statement"]


def test_the_fop_line_of_a_reservation_dump_holds_the_form_of_payment_of_the_sheet_and_ends_there():
    """Item 5 (pilot 5b: 6 of 38 FOP lines had a tail glued to the card number, 4 of them an empty stub '/EXP'). The sheet now gives the
    form of payment whole, with the expiry inside, and the note tells the writer to end the line there. The document type lists no
    expiry, security code or last digits of its own: the one value holds the card and its expiry."""
    reservation = taxonomy.DOCUMENT["travel_pnr_dump"]
    assert reservation.notes == f"Cryptic numbered lines: SSR DOCS, CTCE, CTCM, FOP. {FOP_NOTE}"
    assert "payment_card_number" in reservation.entity_types
    assert not {"card_expiry_date", "card_security_code", "card_last_digits"} & set(reservation.entity_types)


def test_the_form_of_payment_of_a_reservation_is_one_format_with_the_card_number_and_the_expiry_as_its_pieces():
    """Item 5, with package makers (which writes the format line and its maker in one script: the registry compares both at import).
    The example is 'CC' + scheme code + number + '/' + MMYY; the number and the expiry are the two pieces, and the code fits the number."""
    forms = [form for form in taxonomy.ENTITY["payment_card_number"].formats if taxonomy.description_of(form) == "form of payment of a reservation"]
    assert len(forms) == 1
    number, expiry = taxonomy.spans_of(forms[0])
    assert taxonomy.example_of(forms[0]) == f"CCVI{number}/{expiry}"
    assert payment_card(*example_of(forms[0])) and not payment_card("form of payment of a reservation", f"CCAX{number}/{expiry}")
    assert not payment_card("form of payment of a reservation", f"CCVI{number}/1329") and not payment_card("form of payment of a reservation", f"CCVI{number}")


def test_a_title_before_a_name_has_one_rule_in_the_class_text_and_in_the_look_alike_line():
    """Item 8, P1 (pilot 5b: the title of an advocate general before a name had a span at 9 of 27 places; the look-alike line of the type
    said 'No label: a title before a name' without 'short'). One rule in the class text and in the look-alike line, with the same two
    lists as the rule of the find prompt: a short title or a form of address, and Doctor, Professor and Maître in full, have no label;
    every other job noun in full right before the name is a span, also in a heading in capitals."""
    occupation = taxonomy.CLASS["OCCUPATION"]
    assert ("written in full right before a name, also in a heading in capitals (der Generalanwalt Jonas Brandt; OPINION OF ADVOCATE GENERAL "
            "BELL), after a verb of being or working") in occupation.definition
    assert (f"a short title or a form of address before a name {SHORT_TITLES}, {FULL_TITLES} written in full before a name in the forms of every "
            "language (le docteur Lefèvre), a job title in an advert") in occupation.boundary
    lookalikes = taxonomy.ENTITY["occupation_or_job_title"].lookalikes
    assert f"a short title or a form of address before a name {SHORT_TITLES}, and {FULL_TITLES} in full (le docteur Lefèvre)" in lookalikes
    assert not [lookalike for lookalike in lookalikes if lookalike.startswith("a title before a name")]
    # no text of the module holds a shorter list of the short titles
    source = Path(taxonomy.__file__).read_text()
    assert source.count("(Dr., Prof., Me, Ing.") == source.count(SHORT_TITLES) == 2


def test_a_field_of_licence_points_or_of_a_driving_ban_is_the_one_exception_in_the_class_text():
    """Item 8, way a of item M5 (lead ruling of pilot 5b: way a stays). The rule of the find prompt keeps the field name inside the span of a
    field of licence points or of a driving ban with a count or a length; the class text named no exception to 'a field name that is not
    the term stays outside'. The half sentence stands right after the examples of the end rule, with two of the four field examples of
    the find prompt."""
    definition = taxonomy.CLASS["CRIMINAL_RECORD"].definition
    assert f"sin [antecedentes penales] previos), {LICENCE_FIELD}. A record that the text says is empty keeps its span" in definition
    assert re.findall(r"\[([^\[\]]*:[^\[\]]*)\]", class_text("CRIMINAL_RECORD")) == ["Punkte in Flensburg: 5", "Permis de conduire : suspendu 6 mois"]


def test_the_court_in_the_citation_of_a_decision_has_no_label_in_the_class_text():
    """Item 8, P5 (blind read of pilot 5b: 'BGH' before a German citation was ORGANIZATION, ruled a rule conflict). The formats of
    case_citation show the court of a citation without a span and its notes say that the name of the court has no label (decision D40);
    the class text of ORGANIZATION gives a span to the name of one national authority and said nothing about a citation. One sentence
    at the end of the class text, with two citations of the formats as its examples."""
    organization = taxonomy.CLASS["ORGANIZATION"]
    assert "the name of one national or regional authority (Receita Federal, Agenzia delle Entrate, HM Treasury)" in organization.boundary
    assert organization.boundary.endswith(f"as the sender of the document and as the value of a company field. {COURT_OF_A_CITATION}")
    citation = taxonomy.ENTITY["case_citation"]
    assert "the name of the court have no label" in " ".join(citation.notes.split())
    examples = [taxonomy.example_of(form) for form in citation.formats]
    for start in ("BGH, Urteil vom 12. März 2019", "Cass. 1re civ., 12 mars 2019"):
        assert start in COURT_OF_A_CITATION and [example for example in examples if example.startswith(start)], start
