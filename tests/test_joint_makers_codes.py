"""Joint tests of package makers-codes (build round 5, wave 2). They need the label run of the lead (the field labels of the new entity types
in data/synth/pools_wide, rule C11) or a table of another package of the wave (sampler). They may be red in the wave; the lead runs them at
gate G2."""

import datetime
import random
import re
from collections import Counter

import pytest
import test_makers_registry as registry

from piily.synth import makers, taxonomy, wide_sheets
from piily.synth.makers import Context, Person, Unfit, common, contact, tech
from piily.synth.train_sheets import load_pools

makers.load_all()

TECH_TYPES = ("access_code_long", "device_pairing_or_setup_code", "eprescription_access_code", "basic_auth_encoded", "oauth_client_secret", "identity_provider_token",
              "secret_manager_token", "totp_seed_or_otpauth_uri", "master_or_unseal_key", "pem_private_key_escaped_one_line", "one_line_private_key_other_format",
              "medical_device_serial_or_udi")
CONTACT_TYPES = ("lab_or_billing_code", "blood_type", "genotype_or_rsid", "pharmacogenetic_or_hla_type", "raw_sequence_or_variant_file_line")
NEW_TYPES = TECH_TYPES + CONTACT_TYPES
LANGUAGE = {country: lang for lang, countries in taxonomy.LANGUAGE_COUNTRIES.items() for country in countries}
POOLS = load_pools()
TODAY = datetime.date(2026, 11, 24)
# A word of a field label that names the product of one format -> the start of the description of that format.
PRODUCTS = {"vault": "Vault", "doppler": "Doppler", "1password": "1Password", "okta": "Okta", "rails": "Rails", "docker": "Docker", "npm": "npm", "unseal": "Vault"}


def served(entity_id: str) -> list[str]:
    return [country for country in taxonomy.COUNTRY_KEYS if makers.serves(entity_id, country, LANGUAGE[country])]


def a_person(rng: random.Random, country: str) -> Person:
    pools, sex = POOLS[country], rng.choice("FM")
    birth = datetime.date(rng.randint(1945, 2000), rng.randint(1, 12), rng.randint(1, 28))
    return Person(rng.choice(pools["given_female" if sex == "F" else "given_male"]), rng.choice(pools["surname"]), sex, birth, rng.choice(pools["place"]))


@pytest.mark.parametrize("entity_id", NEW_TYPES)
def test_the_label_run_gave_every_new_type_its_field_labels(entity_id):
    """After the label run the pool holds a list of field labels for each new type, in every country where a maker serves it. A type of an
    English-speaking country has English labels in the pool. A type of no such country (the access code of a German e-prescription) has
    none there by the rule of common.english_labels: a file with English keys takes the key that the module holds for each format."""
    countries = served(entity_id)
    assert countries
    for country in countries:
        assert common.field_labels(entity_id, LANGUAGE[country], country), (entity_id, country)
    if any(LANGUAGE[country] == common.ENGLISH for country in countries):
        assert common.english_labels(entity_id), entity_id
    else:
        # Germany, and Italy since the label step of build round 5 (package misc-2)
        assert entity_id == "eprescription_access_code" and sorted(countries) == ["DE", "IT"] and not common.english_labels(entity_id)
        assert all(tech._english_labels(entity_id, description) for description in tech.FORMATS[entity_id])


# A bill and a statement of benefits hold a billing code and no laboratory or drug code (fix round of wave 3, makers/contact.py
# FORMAT_DOCUMENTS). The taxonomy shows a billing code system for eleven country keys (five of wave 3; six with a public source in package
# misc-2); in the other eight the type is Unfit on these two documents.
BILLS = ("health_patient_bill", "insurance_explanation_of_benefits")
BILLING_SYSTEM_COUNTRIES = {"US", "DE", "FR", "CH_DE", "CH_FR", "GB", "IE", "AU", "IT", "ES", "BE"}


@pytest.mark.parametrize("entity_id", NEW_TYPES)
def test_a_new_type_stands_on_every_document_type_that_lists_it_in_every_label_style(entity_id):
    """With the labels of the pool no sheet of a listed document type is left without the value: no Unfit for a label style or a key language.
    Before the label run a type whose formats have English keys only (a client secret, a key in a variable) is Unfit on a sheet with keys of
    the document language. One Unfit is by design: a bill of a country without a billing code system holds no lab_or_billing_code."""
    rng, unfit, without_system = random.Random(f"joint {entity_id}"), Counter(), Counter()
    documents = [document_type.id for document_type in taxonomy.DOCUMENT_TYPES if entity_id in taxonomy.DOCUMENT[document_type.id].entity_types]
    assert set(taxonomy._ALSO_LISTED[entity_id]) <= set(documents)
    for document in documents:
        for country in served(entity_id):
            for style in makers.LABEL_STYLES:
                for english_keys in (False, True):
                    context = Context(LANGUAGE[country], country, taxonomy.DOCUMENT[document].layout, a_person(rng, country), POOLS[country], TODAY,
                                      document_type=document, label_style=style, english_keys=english_keys, date_style="DD/MM/YYYY")
                    try:
                        makers.make(entity_id, rng, context)
                    except Unfit:
                        by_design = entity_id == "lab_or_billing_code" and document in BILLS and country not in BILLING_SYSTEM_COUNTRIES
                        (without_system if by_design else unfit)[document, style, english_keys] += 1
    assert not unfit, dict(unfit)
    combinations = len(makers.LABEL_STYLES) * 2  # label styles x key languages
    assert set(without_system.values()) <= {len(taxonomy.COUNTRY_KEYS) - len(BILLING_SYSTEM_COUNTRIES)}, dict(without_system)
    assert len(without_system) == (len(BILLS) * combinations if entity_id == "lab_or_billing_code" else 0)


@pytest.mark.parametrize("entity_id", TECH_TYPES)
def test_a_label_of_the_pool_that_names_a_product_stands_over_a_format_of_that_product(entity_id):
    rng = random.Random(f"labels {entity_id}")
    for country in served(entity_id):
        for _ in range(150):
            context = Context(LANGUAGE[country], country, rng.choice(("form", "csv", "key_value", "table")), a_person(rng, country), POOLS[country], TODAY)
            made = makers.make(entity_id, rng, context)
            for word, start in PRODUCTS.items():
                if re.search(rf"(?<![a-z]){word}", common.latin(made.cue).lower()):
                    assert made.format.startswith(start) or start in made.format, (entity_id, made.format, made.cue)


@pytest.mark.parametrize("entity_id", NEW_TYPES)
def test_the_registry_rules_hold_for_a_new_type_on_the_real_labels(entity_id):
    """The coverage test and the 1,000-draw test of tests/test_makers_registry.py, for the new types of this package."""
    registry.test_coverage_of_every_country_on_field_and_prose_layouts(entity_id)
    registry.test_1000_draws_follow_the_taxonomy(entity_id)


def test_the_sampler_knows_the_format_of_an_address_in_words_and_the_twin_of_a_long_code():
    """Package sampler: the sheet shows the variation spelled_out_email for the format of contact.py, and a sheet with a long access code holds
    its twin without a label (taxonomy.TWINS, decision D40 N3)."""
    assert wide_sheets.EMAIL_IN_WORDS == contact.IN_WORDS
    assert all(contact.IN_WORDS in {taxonomy.description_of(form) for form in taxonomy.verified_formats(entity_id)}
               for entity_id in ("email_address_personal", "email_address_work"))
    assert "access_code_long" in taxonomy.TWINS
    assert set(tech.FORMATS["access_code_long"]) == {taxonomy.description_of(form) for form in taxonomy.verified_formats("access_code_long")}


def test_a_reader_of_the_sheet_address_meets_no_address_in_words_that_it_cannot_read():
    """makers/registry_finance.py (_mailbox) cuts the e-mail address of the sheet at its at sign: an address in words has none, and the cut
    fails (IndexError). Measured on 2026-11-26: no document type on a layout of WORDS_LAYOUTS lists masked_email_or_name beside an e-mail
    type. Until _mailbox reads the address through contact.written_address, no list may add one."""
    emails = {"email_address_personal", "email_address_work"}
    together = [document_type.id for document_type in taxonomy.DOCUMENT_TYPES
                if document_type.layout in contact.WORDS_LAYOUTS and "masked_email_or_name" in taxonomy.DOCUMENT[document_type.id].entity_types
                and emails & set(taxonomy.DOCUMENT[document_type.id].entity_types)]
    rng = random.Random("masked beside words")
    context = Context("en", "US", "chat", a_person(rng, "US"), POOLS["US"], TODAY)  # three addresses in ten are in words in a chat
    spoken = next(made for made in (makers.make("email_address_personal", rng, context) for _ in range(200)) if made.format == contact.IN_WORDS)
    try:
        masked = makers.make("masked_email_or_name", rng, Context("en", "US", "letter", context.person, POOLS["US"], TODAY, values={"email_address_personal": spoken}))
        reads_words = "@" not in masked.value or masked.value.rpartition("@")[2] == contact.written_address(spoken.value, "en").rpartition("@")[2]
    except IndexError:
        reads_words = False
    assert reads_words or not together, together
