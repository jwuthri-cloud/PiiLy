"""The helpers of makers/common.py: the field labels of the entity types (wide_pools.py builds them), the labels that a sheet shows (domain and
label style), the generator of a person, the way of writing of a column (Way), the home of a person with the place links (wide_pools.py builds
them) and the domain name of an organisation. No network."""

import dataclasses
import datetime
import functools
import json
import random
import re
from collections import Counter, defaultdict

import pytest

from piily.synth import gazetteer, makers, taxonomy, wide_pools
from piily.synth.makers import Context, Person, common
from piily.synth.makers.pooled import FIELD_LABELS, VISIT_PHRASE, _under_head_word
from piily.synth.train_sheets import load_pools

makers.load_all()
LANGUAGES = list(taxonomy.LANGUAGE_COUNTRIES)
LANGUAGE_OF = {country: language for language, countries in taxonomy.LANGUAGE_COUNTRIES.items() for country in countries}
POOLS = load_pools()
# The pairs of classes that may share a label, and only between entity types that the shape of the value shows. The value of the one type holds,
# or looks like, a value of the other: a profile page is a web address, a host name holds the name of its owner, a masked value stands under the
# label of the full value, a post-office box is a line of an address, "UID" is a Swiss company number and a directory login.
ALLOWED_SHARED = {frozenset(pair) for pair in (
    ("PROFILE_URL", "URL"), ("PROFILE_URL", "USERNAME"), ("HOSTNAME", "PERSON_NAME"), ("HOSTNAME", "IP_ADDRESS"), ("ORGANIZATION", "PERSON_NAME"),
    ("LOCATION", "ORGANIZATION"), ("POSTAL_CODE", "STREET_ADDRESS"), ("PHONE", "STREET_ADDRESS"), ("COMPANY_ID", "USERNAME"),
    ("EMAIL", "PARTIAL_IDENTIFIER"), ("BANK_ACCOUNT", "PARTIAL_IDENTIFIER"),
)}
PERSON = Person("Ginevra", "Bellandi", "F", datetime.date(1987, 3, 12), {"city": "Lucca", "postcode": "55100", "region": "Toscana"})


def record(language: str) -> dict:
    return wide_pools.read_scope(language)["lists"][FIELD_LABELS]


def answer(type_id: str, countries: list[str], labels: list[str]) -> dict:
    return {"stratum": common.TYPE_LABELS, "prompt": "p", "answer": [{"type": type_id, "groups": [{"countries": countries, "labels": labels}]}]}


def verdict(label: str, type_id: str) -> dict:
    return {"stratum": wide_pools.SHARED_LABELS, "prompt": "p", "answer": [{"label": label, "type": type_id}]}


def pooled_district(name: str, label: str) -> str:
    """A district of the place links as it stands under a field label that is its head word: the name with its own article ("L'Aquila")."""
    return _under_head_word(name, (label,))


# ---- the saved labels ----

@pytest.mark.parametrize("language", LANGUAGES)
def test_every_sheet_and_pool_type_has_labels_where_it_exists(language):
    labels, reviewed = record(language)[common.TYPE_LABELS], wide_pools.label_subjects(language)
    wanted = {entity_type.id: tuple(country for country in taxonomy.LANGUAGE_COUNTRIES[language] if country in (entity_type.countries or taxonomy.COUNTRY_KEYS))
              for entity_type in taxonomy.ENTITY_TYPES if entity_type.source in ("sheet", "pool")}
    assert {type_id: tuple(by_country) for type_id, by_country in labels.items()} == {type_id: countries for type_id, countries in wanted.items() if countries}
    for type_id, by_country in labels.items():
        least = 1 if type_id in reviewed else wide_pools.MIN_TYPE_LABELS  # a placed pool type has its 2 to 4 reviewed labels, less a foreign spelling
        for country, found in by_country.items():
            most = wide_pools.MAX_TYPE_LABELS + len(wide_pools.unnamed_kinds(type_id, found[:wide_pools.MAX_TYPE_LABELS]))  # one more per kind of number
            assert least <= len(found) <= most and len(found) == len(set(found)), (type_id, country)
            wrong = common.NOT_A_LABEL.get((type_id, language))  # a label of the list that is no label of the type is left out
            assert common.field_labels(type_id, language, country) == tuple(label for label in found if wrong is None or not wrong.search(label))


@pytest.mark.parametrize("language", LANGUAGES)
def test_labels_are_clean_and_pass_the_checks_of_today(language):
    saved = record(language)
    for type_id, by_country in saved[common.TYPE_LABELS].items():
        for country, found in by_country.items():
            for label in found:
                assert label and label == label.strip() and not wide_pools.type_label_fault(label, type_id, language, country), (type_id, country, label)
            assert not (country == "CH_DE" and any("ß" in label for label in found)), type_id
    # the answers that the file keeps give the same labels again; every label of two classes has a verdict; the builder has nothing to ask
    assert wide_pools.with_type_labels(saved, language, saved["prompts"])[common.TYPE_LABELS] == saved[common.TYPE_LABELS]
    assert wide_pools.is_complete(saved, FIELD_LABELS, language)


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_label_shows_one_class(language):
    """No entity type that only a cue shows has a label of a type of another class in the language. Shape types share labels inside ALLOWED_SHARED."""
    holders = defaultdict(set)
    for type_id, by_country in record(language)[common.TYPE_LABELS].items():
        for label in (label for found in by_country.values() for label in found):
            holders[label.casefold()].add(type_id)
    shared = {label: type_ids for label, type_ids in holders.items() if len({taxonomy.ENTITY[type_id].label_class for type_id in type_ids}) > 1}
    assert not {label: type_ids for label, type_ids in shared.items() if any(taxonomy.ENTITY[type_id].evidence == "cue" for type_id in type_ids)}
    assert not {label: type_ids for label, type_ids in shared.items()
                if frozenset(taxonomy.ENTITY[type_id].label_class for type_id in type_ids) not in ALLOWED_SHARED}


def test_national_numbers_have_their_national_names():
    assert {"NIR", "N° de sécurité sociale"} <= set(common.field_labels("fr_nir", "fr", "FR"))
    assert {"Steuer-ID", "IdNr."} <= set(common.field_labels("de_steuer_id", "de", "DE"))
    assert {"SSN", "Social Security Number"} <= set(common.field_labels("us_ssn", "en", "US"))
    assert {"Codice fiscale", "C.F."} <= set(common.field_labels("it_codice_fiscale", "it", "IT"))
    assert "CPF" in common.field_labels("br_cpf", "pt", "BR") and "CURP" in common.field_labels("mx_curp", "es", "MX")
    # one language, two countries, two words
    assert "ZIP code" in common.field_labels("postal_code_us", "en", "US") and "Postcode" in common.field_labels("postal_code_gb", "en", "GB")
    assert "Senha" in common.field_labels("password_human_chosen", "pt", "BR") and "Palavra-passe" in common.field_labels("password_human_chosen", "pt", "PT")


# ---- field_label and owned ----

def in_document(language: str, country: str, document_type: str = "", label_style: str = "words") -> Context:
    return Context(language, country, "form", PERSON, POOLS[country], datetime.date(2026, 11, 24), document_type=document_type, label_style=label_style)


def a_document_of(domain: str) -> str:
    """The id of a document type of the domain."""
    return next(document.id for document in taxonomy.DOCUMENT.values() if document.domain == domain)


def test_field_label_is_one_of_the_labels_and_the_same_for_a_seed():
    for language, countries in taxonomy.LANGUAGE_COUNTRIES.items():
        context = in_document(language, countries[0])
        for type_id in ("person_full_name", "date_of_birth_numeric", "payment_card_number", "password_human_chosen", "marital_status"):
            drawn = [common.field_label(random.Random(seed), type_id, context) for seed in range(40)]
            assert drawn == [common.field_label(random.Random(seed), type_id, context) for seed in range(40)]
            assert set(drawn) <= set(common.field_labels(type_id, language, countries[0])) and len(set(drawn)) > 1


def test_field_label_is_written_in_the_label_style_of_the_sheet():
    """Before, one form held "Date of birth" beside "full_name": the label was drawn from the words and the keys of the list alike."""
    labels = common.field_labels("person_full_name", "en", "US")
    assert {"Full name", "full_name", "fullName"} <= set(labels)
    for style, shape in (("words", r"[A-Z][a-z]+(?: [a-z]+)*"), ("snake", r"[a-z]+(?:_[a-z]+)*"), ("camel", r"[a-z]+(?:[A-Z][a-z]+)*")):  # a key of the words of a label: "name", "full_name"
        drawn = {common.field_label(random.Random(seed), "person_full_name", in_document("en", "US", label_style=style)) for seed in range(60)}
        assert all(re.fullmatch(shape, label) for label in drawn), (style, drawn)
    assert common.shown_labels(("City", "Town", "city", "zip"), "", "words") == ("City", "Town")  # a lower-case word alone is a column name
    assert common.shown_labels(("mailto", "href"), "", "words") == ("mailto", "href") and common.shown_labels(("City", "city"), "", "snake") == ("city",)
    assert common.shown_labels(("Sterbedatum", "†"), "", "words") == ("Sterbedatum", "†")
    assert common.shown_labels(("Sterbedatum", "†"), "", "snake") == ("sterbedatum",)  # a sign alone has no key form


def test_a_sheet_shows_no_label_of_another_domain():
    """Before, a device inventory held "Applicant name" and a goods receipt "Patient name": a maker did not know the domain of the document."""
    labels = ("Full name", "Applicant name", "Patient name", "Customer name")
    assert common.shown_labels(labels, "", "words") == labels  # outside a sheet
    # a label with a role stands where the scene of the document type has the role (round 4): a licence e-mail goes to a customer
    assert common.shown_labels(labels, a_document_of("it_helpdesk"), "words") == ("Full name",)
    assert common.shown_labels(labels, "it_helpdesk_licence_email", "words") == ("Full name", "Customer name")
    assert common.shown_labels(labels, "health_intake_form", "words") == ("Full name", "Patient name")
    assert common.shown_labels(labels, "recruitment_application_form", "snake", True, labels) == ("full_name", "applicant_name")
    inventory = in_document("en", "US", a_document_of("it_helpdesk"))
    assert inventory.domain == "it_helpdesk" and common.labels_for(labels, inventory) == ("Full name",)
    with pytest.raises(makers.Unfit):  # the document does not hold this field
        common.labels_for(("Patient name", "Nom du patient"), inventory)
    drawn = {common.field_label(random.Random(seed), "person_full_name", inventory) for seed in range(200)}
    assert "Full name" in drawn and not drawn & {"Patient name", "Applicant name"}
    for words, domains in common.DOMAIN_WORDS:
        assert domains <= set(taxonomy.DOMAIN), words.pattern


@pytest.mark.parametrize("type_id, language, country", [
    ("us_ssn", "fr", "FR"),  # the type does not exist in a country of the language
    ("fr_nir", "fr", "BE"),  # the type does not exist in this country
    ("fr_nir", "fr", "US"),  # the country does not write the language
    ("conviction_or_sentence", "en", "US"),  # an annotator type has no sheet value
    ("no_such_type", "en", "US"),
])
def test_field_label_raises_where_the_type_has_no_label(type_id, language, country):
    with pytest.raises(KeyError):
        common.field_label(random.Random(0), type_id, in_document(language, country))


def test_owned_gives_the_same_draws_for_the_same_person_and_key():
    draws = [common.owned(PERSON, "passport").randrange(10**6) for _ in range(2)]
    assert draws == [383211, 383211]  # the draws of government._owned on 2026-11-24: a change here changes every number that a person holds
    assert common.owned(PERSON, "login").randrange(10**6) != draws[0]
    other = Person("Ginevra", "Bellandi", "F", datetime.date(1987, 3, 13), PERSON.birth_place)
    assert common.owned(other, "passport").randrange(10**6) != draws[0]


# ---- the checks of the builder ----

def test_checks_drop_values_other_languages_and_foreign_spellings():
    fault = wide_pools.type_label_fault
    assert fault("Date de naissance", "date_of_birth_numeric", "fr", "FR") == ""
    assert fault("", "fr_nir", "fr", "FR") == "shape" and fault("NIR: 15 chiffres", "fr_nir", "fr", "FR") == "shape"
    assert fault("email=", "email_in_url_or_header", "fr", "FR") == "shape"
    assert fault("NIR 263066952131751", "fr_nir", "fr", "FR") == "value" and fault("Kontakt info@firma.de", "email_address_work", "de", "DE") == "value"
    assert fault("Social security number", "fr_nir", "fr", "FR") == "language" and fault("N° de sécurité sociale", "us_ssn", "en", "US") == "language"
    assert fault("Téléphone", "phone_fr", "fr", "FR") == ""  # "phone" inside a French word
    assert fault("Vorname", "person_given_name", "de", "DE") == "" and fault("Name", "person_full_name", "de", "DE") == ""
    assert fault("Name", "person_full_name", "fr", "FR") == "language"
    # English stays in the key of a data export of a type of every country, and in every label of a technical type
    assert fault("first_name", "person_given_name", "it", "IT") == "" and fault("First name", "person_given_name", "it", "IT") == "language"
    assert fault("tax_id", "de_steuer_id", "de", "DE") == "language" and fault("API key name", "generic_api_key", "es", "ES") == ""
    licence, register = ("Driving licence number", "driving_licence_other_country", "en"), ("Registo n.º", "civil_registry_record_number", "pt")
    assert fault(*licence, "US") == "spelling" and fault(*licence, "GB") == "" and fault(*register, "BR") == "spelling" and fault(*register, "PT") == ""


def test_a_label_of_two_classes_goes_to_one_class():
    """login_name (USERNAME) and customer_number (CUSTOMER_ID) are cue types, payment_card_number (PAYMENT_CARD) and ch_ahv (SOCIAL_SECURITY_NUMBER) shape types."""
    prompts = [answer("login_name", ["DE", "AT", "CH_DE"], ["Benutzername", "Kennung", "Nummer", "Straße des Kontos"]),
               answer("customer_number", ["DE", "AT", "CH_DE"], ["Kundennummer", "Kennung", "Nummer", "Familienstand"]),
               answer("payment_card_number", ["DE", "AT", "CH_DE"], ["Kartennummer", "Nummer"]),
               answer("ch_ahv", ["CH_DE", "DE", "FR"], ["AHV-Nr."])]
    placed = {"marital_status": ["Familienstand"]}
    checked = wide_pools.checked_type_labels("de", prompts, placed)
    kept = ["Benutzername", "Straße des Kontos"]
    assert checked.labels["login_name"] == {"DE": kept, "AT": kept, "CH_DE": ["Benutzername", "Strasse des Kontos"]}  # Swiss German has no ß
    assert checked.labels["customer_number"]["DE"] == ["Kundennummer"]  # "Familienstand" is the reviewed label of a placed type of another class
    assert checked.labels["payment_card_number"]["DE"] == ["Kartennummer", "Nummer"]  # no verdict: the label stays with the shape type only
    assert checked.labels["ch_ahv"] == {"CH_DE": ["AHV-Nr."]}  # a country outside the type or the language is left out
    assert checked.labels["marital_status"]["DE"] == ["Familienstand"]  # a placed type has its reviewed labels
    assert sorted(checked.unjudged) == ["kennung", "nummer"] and checked.unjudged["kennung"] == ["customer_number", "login_name"]
    assert checked.rejected["customer_number"] == ["Kennung", "Nummer", "Familienstand"]
    assert checked.dropped == {"shared": 12, "other_class": 3, "not_asked": 2}
    # the judge gives "Kennung" to the login and names no type for "Nummer"
    judged = wide_pools.checked_type_labels("de", [*prompts, verdict("Kennung", "login_name"), verdict("Nummer", "")], placed)
    assert judged.labels["login_name"]["DE"] == ["Benutzername", "Kennung", "Straße des Kontos"] and judged.labels["customer_number"]["DE"] == ["Kundennummer"]
    assert judged.labels["payment_card_number"]["DE"] == ["Kartennummer", "Nummer"] and not judged.unjudged


def test_a_rerun_asks_the_types_with_too_few_labels():
    saved = record("it")
    assert wide_pools.short_types("it", saved[common.TYPE_LABELS]) == []
    fewer = {**saved[common.TYPE_LABELS], "it_codice_fiscale": {"IT": ["Codice fiscale", "C.F."]}, "marital_status": {"IT": ["Stato civile"]}}
    assert wide_pools.short_types("it", fewer) == ["it_codice_fiscale"]  # a placed type is never asked: it has its reviewed labels
    checked = wide_pools.TypeLabels(fewer, {}, {type_id: [] for type_id in fewer} | {"it_codice_fiscale": ["Tax code"]}, {})
    prompt = wide_pools.type_labels_prompt("it", ["it_codice_fiscale"], checked)
    assert "- it_codice_fiscale [IT]: " in prompt and "It has these labels already, give other ones: Codice fiscale; C.F.." in prompt
    assert "Never give these again" in prompt and "Tax code." in prompt and "Language: Italian." in prompt


def test_a_type_with_kinds_of_number_is_asked_until_a_written_label_names_each_kind():
    """Decision 13 of gate G3. The maker of a lab number puts a number only under a label that names its kind (makers/government.py
    NAMED_KINDS). The five English countries had nine labels and none of a report number ('Report number' is also the label of a police
    report, and the judge gave it to no class), and the builder asked a type only when it had fewer than MIN_TYPE_LABELS labels: 0 report
    numbers were made in English. Now the type is asked while a kind has no written label, the prompt names the kind, and the label of that
    kind is kept beyond the limit of MAX_TYPE_LABELS, because an answer to a second ask stands after the labels of the first."""
    lab, countries = "order_accession_specimen_or_report_number", list(taxonomy.LANGUAGE_COUNTRIES["en"])
    nine = ["Accession number", "Accession no.", "Specimen number", "Specimen no.", "Lab order number", "Requisition number", "Sample ID",
            "accession_number", "specimen_id"]
    saved = record("en")
    labels = {**saved[common.TYPE_LABELS], lab: dict.fromkeys(countries, nine)}
    named = {**labels, lab: dict.fromkeys(countries, [*nine, "Lab report number"])}
    assert lab in wide_pools.short_types("en", labels) and lab not in wide_pools.short_types("en", named)
    assert wide_pools.unnamed_kinds(lab, nine) == ["report"] and wide_pools.unnamed_kinds(lab, [*nine, "report_number"]) == ["report"]  # a key is no written label
    assert wide_pools.unnamed_kinds(lab, [*nine, "Lab report number"]) == [] and wide_pools.unnamed_kinds("us_ssn", ["SSN"]) == []
    assert wide_pools.unnamed_kinds(lab, ["Specimen/order number", "Lab number"]) == ["accession", "specimen", "order", "report"]  # two kinds, no kind
    checked = wide_pools.TypeLabels(labels, {}, {type_id: [] for type_id in labels} | {lab: ["Report number"]}, {})
    prompt = wide_pools.type_labels_prompt("en", [lab], checked)
    assert "No written label names these numbers yet, so give two or more labels for each of them first: report." in prompt
    assert "Never give these again" in prompt and "Report number." in prompt
    # the answers of the first ask without the labels of the type, then ten labels of the first ask and a second answer
    others = [{**asked, "answer": [item for item in asked["answer"] if item["type"] != lab]} for asked in saved["prompts"] if asked["stratum"] == common.TYPE_LABELS]
    judged = [asked for asked in saved["prompts"] if asked["stratum"] == wide_pools.SHARED_LABELS]
    first, second = answer(lab, countries, [*nine, "Laboratory accession number"]), answer(lab, countries, ["Lab order no.", "Lab report number", "Lab report no."])
    before = wide_pools.checked_type_labels("en", [*others, *judged, first], saved["labels"]).labels
    assert before[lab]["US"] == [*nine, "Laboratory accession number"] and lab in wide_pools.short_types("en", before)
    after = wide_pools.checked_type_labels("en", [*others, *judged, first, second], saved["labels"]).labels
    assert after[lab]["US"] == [*nine, "Laboratory accession number", "Lab report number"] and lab not in wide_pools.short_types("en", after)
    for type_id in ("imaging_study_identifier", "health_authorisation_or_referral_number"):  # the two other types with kinds: nothing to ask today
        assert not any(wide_pools.unnamed_kinds(type_id, found) for found in saved[common.TYPE_LABELS][type_id].values()), type_id
    for language in LANGUAGES:  # every label of a list is within the limit, but for the one label of a kind that the first ten do not name
        for type_id, by_country in record(language)[common.TYPE_LABELS].items():
            for found in by_country.values():
                assert len(found) <= wide_pools.MAX_TYPE_LABELS + len(wide_pools.unnamed_kinds(type_id, found[:wide_pools.MAX_TYPE_LABELS])), (language, type_id)


# ---- formats ----

def test_a_description_ends_at_the_first_colon():
    """The example of 49 formats holds ": " ("after a fax cue: Fax: [+49 30 23125 199]"): the description is the text before the first one."""
    assert "after a fax cue" in common.descriptions("fax_number", "DE", "de") and "Spanish" in common.descriptions("person_signature_block", "ES", "es")
    for type_id, country, language in (("fax_number", "DE", "de"), ("marital_status", "FR", "fr"), ("gps_dms", "US", "en"), ("place_of_birth", "BR", "pt")):
        forms = taxonomy.formats_for(type_id, country, language)
        assert common.descriptions(type_id, country, language) == tuple(taxonomy.description_of(form) for form in forms)
        assert not any(": " in description for description in common.descriptions(type_id, country, language))
    # a format that names a language is offered to a document of that language only
    assert "fr" in common.descriptions("marital_status", "FR", "fr") and "fr" not in common.descriptions("marital_status", "FR", "de")


# ---- the way of writing ----

def a_context(person: Person = PERSON, country: str = "IT", column: dict | None = None, today: datetime.date = datetime.date(2026, 11, 24)) -> Context:
    return Context(LANGUAGE_OF[country], country, "csv", person, POOLS[country], today, column=column or {})


def test_a_way_draws_on_a_first_row_and_repeats_the_first_row_in_a_column():
    way = common.Way(random.Random(1), a_context(), "date_event")
    chosen = [way.pick(("/", "-", ".")), way.pick(("02d", "d"), (1, 0)), way.pick(("a", "b"), rng=random.Random(5))]
    first = way.styled(makers.whole("03/04/2021", "numeric", "Date"))
    assert way.first is None and chosen[1] == "02d" and json.loads(first.style) == chosen
    assert chosen[2] == random.Random(5).choices(("a", "b"))[0]  # the generator of the owner draws its choice
    assert common.Way(random.Random(1), a_context(), "date_event").styled(makers.whole("x-value", "numeric")).style == ""  # no choice, no style
    for seed in range(20):  # a further row takes the choices of the first row, whatever its generator and its weights
        row = common.Way(random.Random(seed), a_context(column={"date_event": first}), "date_event")
        assert [row.pick(("/", "-", ".")), row.pick(("02d", "d"), (0, 1)), row.pick(("a", "b"))] == chosen
        assert row.styled(makers.whole("05/06/2021", "numeric", "Date")).style == first.style
    assert common.Way(random.Random(1), a_context(column={"date_of_death": first}), "date_event").first is None  # the column of another type
    in_column = common.Way(random.Random(1), a_context(column={"date_event": first}), "date_event")
    assert in_column.takes("numeric", 0.0) and not in_column.takes("ISO", 1.0)  # a format that the maker chooses: the one of the first row
    assert way.takes("ISO", 1.0) and not way.takes("ISO", 0.0)  # a first row takes it with its share


def test_a_way_is_unfit_when_the_value_cannot_be_written_like_the_first_row():
    first = dataclasses.replace(makers.whole("5 ft 7 in", "US", "Height"), style=json.dumps(["height", "{feet} ft {inches} in"]))
    column = a_context(column={"height_or_weight": first})
    row = common.Way(random.Random(0), column, "height_or_weight")
    assert row.pick(("height", "weight")) == "height"
    with pytest.raises(makers.Unfit):  # a baby is measured in inches: it has not the choice of the first row
        row.pick(("{inches} in", "{inches} inches"))
    row = common.Way(random.Random(0), column, "height_or_weight")
    row.pick(("height", "weight"))
    with pytest.raises(makers.Unfit):  # the first row made one more choice
        row.styled(makers.whole("172 cm", "US", "Height"))
    row = common.Way(random.Random(0), a_context(column={"height_or_weight": makers.whole("172 cm", "ID form", "Height")}), "height_or_weight")
    with pytest.raises(makers.Unfit):  # the first row made no choice
        row.pick(("height", "weight"))


def test_fill_pattern_draws_alternatives_and_digits():
    rng = random.Random(3)
    filled = {common.fill_pattern(rng, ", Apt Z{A|B}, N#") for _ in range(300)}
    assert all(re.fullmatch(r", Apt [1-9][AB], [2-9]\d", text) for text in filled) and len(filled) > 100


# ---- the home address ----

def a_person(rng: random.Random, country: str, age_days: tuple[int, int] = (18 * 366, 90 * 365), today: datetime.date = datetime.date(2026, 11, 24)) -> Person:
    pool, sex = POOLS[country], rng.choice("FM")
    birth = today - datetime.timedelta(days=rng.randint(*age_days))
    return Person(rng.choice(pool["given_female" if sex == "F" else "given_male"]), rng.choice(pool["surname"]), sex, birth, rng.choice(pool["place"]))


def test_a_person_has_one_home():
    rng = random.Random(11)
    for country in taxonomy.COUNTRY_KEYS:
        person = a_person(rng, country)
        home = common.home(a_context(person, country))
        assert home == common.home(a_context(person, country)) and home != common.home(a_context(a_person(rng, country), country))
        assert re.fullmatch(common.POSTCODE_SHAPE[country], home.postcode) and home.street


def test_every_irish_home_has_its_own_eircode_and_dublin_has_its_routing_keys():
    """One Eircode is one address. The pool holds one Dublin entry with one code: before, every person in Dublin had the Eircode D02 XY45."""
    rng = random.Random(12)
    homes = [common.home(a_context(a_person(rng, "IE"), "IE")) for _ in range(3000)]
    dublin = [home for home in homes if home.place["city"] == "Dublin"]
    assert len({home.postcode for home in homes}) > 2990
    assert 0.2 < len(dublin) / len(homes) < 0.3 and {home.postcode[:3] for home in dublin} == set(common.DUBLIN_KEYS)
    assert 0.003 < sum(home.postcode.startswith("D6W") for home in homes) / len(homes) < 0.03  # the special key


def test_special_homes_have_the_formats_of_the_taxonomy_with_their_shares():
    rng = random.Random(13)
    shapes = {
        common.HOUSE_NAME: r"[A-ZÁÉÍÓÚ][A-Za-záéíóúÁÉÍÓÚ' ]+, .+", common.LIEU_DIT: r"Lieu-dit .+", common.LANDMARK: r"Km \d+ .+, .+", common.BRAZILIAN_RURAL: r"Rodovia BR-\d{3}, km \d+",
        common.RURAL_ROUTE: r"RR \d Box \d+", common.MILITARY_MAIL: r"(PSC|Unit) \d+ Box \d+", common.RURAL_LOT: r"Lot \d+ .+", common.PARCEL_LOCKER: r"Packstation \d{3}",
    }
    for country, specials in common.SPECIAL_HOMES.items():
        homes = [common.home(a_context(a_person(rng, country), country)) for _ in range(4000)]
        for special, share in specials:
            found = [home for home in homes if home.special == special]
            assert 0.5 * share < len(found) / len(homes) < 1.6 * share, (country, special, len(found))
            assert all(re.fullmatch(shapes[special], home.street) and not home.number and not home.unit for home in found), special
        if country == "US":
            posts = [home for home in homes if home.special == common.MILITARY_MAIL]
            assert all(home.place["city"] in ("APO", "FPO") and home.place["region"] in ("AE", "AP", "AA") and re.fullmatch(r"\d{5}", home.postcode) for home in posts)
    assert {special for specials in common.SPECIAL_HOMES.values() for special, _ in specials} == set(shapes)
    plain = [common.home(a_context(a_person(rng, "ES"), "ES")) for _ in range(2000)]
    assert all(home.unit for home in plain if home.number) and not any(home.unit for home in plain if not home.number)  # a street without numbers has no flats
    assert 0.2 < sum(home.shows_unit for home in plain) / len(plain) < 0.4


def test_the_special_homes_draw_from_sixty_names_or_more():
    """Before, the special forms drew from hand lists of 5 to 16 names: 16 house names, 14 lieux-dits, 5 roads, 6 landmarks, 8 highways."""
    assert set(wide_pools.PART_STRATA) == {"GB", "IE", "FR", "CO", "MX", "BR"}
    for country, strata in wide_pools.PART_STRATA.items():
        record = wide_pools.read_scope(country)["lists"][common.ADDRESS_PARTS]
        assert set(record["names"]) == set(strata) and wide_pools.is_complete(record, common.ADDRESS_PARTS, country)
        for stratum, (_, shape) in strata.items():
            names = record["names"][stratum]
            assert len(names) == len(set(names)) >= wide_pools.MIN_PART_NAMES and all(re.fullmatch(shape, name) for name in names), (country, stratum)
        assert wide_pools.checked_parts(country, record["prompts"])["names"] == record["names"]  # --recheck changes nothing
    rng = random.Random(17)
    for country, least in (("GB", 40), ("IE", 50), ("FR", 30), ("BR", 30)):
        lines = {home.street.split(", ")[0] for home in (common.home(a_context(a_person(rng, country), country)) for _ in range(6000)) if home.special}
        assert len(lines) >= least, (country, len(lines))
    answer = {"stratum": "federal_highways", "prompt": "p", "answer": ["BR-101", "BR-101", " BR-116 ", "101", "BR-999", "a road"]}
    assert wide_pools.checked_parts("BR", [answer]) == {"names": {"federal_highways": ["BR-101", "BR-116"]}, "counts": {"federal_highways": 2, "dropped": {"federal_highways": 4}}}


ADDRESS_TYPES = ("postal_address_full", "street_address_line", "address_unit", "address_structured_syntax", "city")
PLACE_TYPES = ("district_or_county", "region_or_state", "country")  # the place values that are no part of the address
NO_TOWN_FORMATS = {"CO/MX landmark address", "BR rural"}  # these forms of postal_address_full name no town
PERSONS = 300  # per country; results/logs/wide_fix2/makers-people/place_report.py runs the same check on 2,000 persons per country
PLACE_LAYOUTS = ("form", "csv", "letter")


def address_values(rng: random.Random, country: str, layout: str) -> tuple[Context, dict[str, makers.Made]]:
    """Every address value that a new person of the country can have, each from its own generator."""
    context = Context(LANGUAGE_OF[country], country, layout, a_person(rng, country), POOLS[country], datetime.date(2026, 11, 24))
    postal_type = next(entity_type.id for entity_type in taxonomy.entity_types_of("POSTAL_CODE") if country in entity_type.countries)
    values = {}
    full = "postal_address_full"  # made last, as on a sheet: it reads the town and the street values of the person (makers.AFTER)
    for type_id in (*(type_id for type_id in ADDRESS_TYPES if type_id != full), *PLACE_TYPES, postal_type, full):
        if makers.serves(type_id, country, LANGUAGE_OF[country]):
            try:
                reader = dataclasses.replace(context, values=dict(values)) if type_id == full else context
                values["postal_code" if type_id == postal_type else type_id] = makers.make(type_id, random.Random(rng.random()), reader)
            except makers.Unfit:
                pass
    return context, values


def disagreements(country: str, values: dict[str, makers.Made]) -> list[str]:
    """What is wrong between the address values of one person. The full address is the reference: it starts with the street line. In running
    text a street line can be the street name alone, or the corner of the street with another street."""
    found, full = [], values["postal_address_full"]
    address, town_shown = full.value, full.format not in NO_TOWN_FORMATS
    line = values.get("street_address_line")
    if line is not None and line.format == "street name alone in prose":
        found += ["the street name is not in the full address"] * (line.value not in address)
        line = None
    elif line is not None and line.format == "intersection":
        found += ["no street of the corner is in the full address"] * (not any(street in line.value and street in address for street in POOLS[country]["street"]))
        line = None
    if line is not None and not address.startswith(line.value):
        found.append("the street line is not the start of the full address")
    unit = values.get("address_unit")
    if unit is not None:
        if line is not None and not unit.value.startswith(line.value):
            found.append("the line with its unit is not the street line of the home")
        if not (address.startswith(unit.value) or unit.value.startswith(address.split(", ")[0])):
            found.append("the line with its unit is another street than the full address")
    city = values.get("city")
    if city is not None and town_shown and city.value not in address:
        found.append("the town is not in the full address")
    code = values.get("postal_code")
    if code is not None and town_shown and country != "CO":  # a Colombian address holds no postal code
        core = re.sub(r"^(B|CH|D|A)-", "", code.value).split("-")[0] if code.format in ("ZIP+4", "with country prefix") else code.value
        if core.replace("-", "") not in address.replace("-", ""):
            found.append("the postal code is not in the full address")
    structured = values.get("address_structured_syntax")
    if structured is not None:
        fields = {part.entity_type: structured.text[part.start:part.end].casefold() for part in structured.parts}
        if not address.casefold().startswith(fields["address_structured_syntax"]):
            found.append("the street field of the structured address is not the start of the full address")
        if city is not None and fields["city"] != city.value.casefold():
            found.append("the town field of the structured address is not the town")
        if code is not None and code.format not in ("ZIP+4", "with country prefix", "without hyphen", "old 4-digit form"):
            if next(text for type_id, text in fields.items() if type_id.startswith("postal_code")) != code.value.casefold():
                found.append("the postal code field of the structured address is not the postal code")
    return found


@functools.cache
def place_links(country: str) -> dict:
    return wide_pools.read_scope(country)["lists"][common.PLACE_LINKS]


def homes_of(country: str, values: dict[str, makers.Made]) -> list[dict]:
    """The places of the place links in which the address values put the person: the places of the town value (without a town value: of the towns
    that the full address names), and among them those whose postal code of the pool the full address holds, when it holds one."""
    address, city = values["postal_address_full"].value, values.get("city")
    named = [place for place in place_links(country)["places"]
             if (place["city"] == city.value if city is not None else re.search(rf"(?<!\w){re.escape(place['city'])}(?!\w)", address))]
    if country == "IE":  # a home gets an Eircode of its own: the code of the address is not the code of the pool
        return named
    return [place for place in named if place["postcode"] in address] or named


def place_disagreements(country: str, values: dict[str, makers.Made]) -> list[str]:
    """What is wrong between the region, the district and the country of one person and the home that the address values show. The check reads
    the place links itself: it does not call common.home()."""
    found, homes, regions = [], homes_of(country, values), place_links(country)["regions"]
    whole = (common.WHOLE_KEY_REGION[country],) if country in common.WHOLE_KEY_REGION else ()
    region = values.get("region_or_state")
    if region is not None:
        fitting = set()  # the region of the home or a region around it (Québec: the province), when it is of the first level (decision S05)
        for place in homes:
            fitting |= {place["region"], *regions["around"].get(place["region"], ()), *whole}
        if region.value not in fitting or not gazetteer.region_of(region.value, country):
            found.append("the region is not the region of the home")
    district = values.get("district_or_county")
    if district is not None:
        # the county, the quarters, and the region of the links where it is a unit below the first level (a département, a county of England)
        names = [name for place in homes for name in (place["county"], *place["quarters"], "" if gazetteer.region_of(place["region"], country) else place["region"])
                 if name]
        in_links = any(name == district.value or name.endswith((" " + district.value, "'" + district.value))
                       or district.value == pooled_district(name, district.cue) for name in names)
        in_address = country == "MX" and f"Col. {district.value.removeprefix('colonia ')}" in values["postal_address_full"].value
        if not in_links and not in_address:
            found.append("the district is no county and no quarter of the home")
    stated = values.get("country")
    if stated is not None and stated.value not in common.COUNTRY_NAMES[country] and not VISIT_PHRASE.search(stated.cue):
        found.append("the country is not the country of the home")
    return found


def home_problems(country: str, persons: int, seed: str) -> tuple[Counter, Counter]:
    """The disagreements between the place values of `persons` new persons of a country on the layouts form, csv and letter, and how many
    values of each type were made."""
    rng, wrong, made = random.Random(seed), Counter(), Counter()
    for index in range(persons):
        _, values = address_values(rng, country, PLACE_LAYOUTS[index % 3])
        assert len(values) >= 2
        made.update(list(values))
        for problem in disagreements(country, values) + place_disagreements(country, values):
            wrong[problem] += 1
    return wrong, made


@pytest.mark.parametrize("country", taxonomy.COUNTRY_KEYS)
def test_the_place_values_of_one_person_are_parts_of_one_home(country):
    """Persons with every place value that the country serves: no value names another street, town, postal code, district, region or country
    of residence. Before, address_unit and address_structured_syntax drew a street and a place of their own, and the region, the district and
    the country were free draws of their lists ("Country: Denmark" over an address in Toledo OH, "County: Headingley" in Coventry)."""
    wrong, made = home_problems(country, PERSONS, f"one home {country}")
    assert not wrong, dict(wrong)
    assert made["region_or_state"] > 0.9 * PERSONS and made["country"] == PERSONS and made["district_or_county"] > 0.1 * PERSONS


def test_the_check_of_the_places_finds_a_value_of_another_place():
    rng = random.Random(15)
    for country, other_region, other_district in (("US", "Denmark", "Headingley"), ("PT", "Faro", "Benavente"), ("GB", "Kent", "Cook County")):
        _, values = address_values(rng, country, "form")
        while values["postal_address_full"].format != country or other_region in values["postal_address_full"].value:
            _, values = address_values(rng, country, "form")
        assert not place_disagreements(country, values)
        wrong = values | {"region_or_state": makers.whole(other_region, "names", "Region"), "district_or_county": makers.whole(other_district, "county", "County"),
                          "country": makers.whole("Denmark", "name", "Country")}
        assert len(place_disagreements(country, wrong)) == 3


def test_a_home_lies_in_one_region_with_its_code_its_county_and_one_quarter():
    rng = random.Random(16)
    for country in taxonomy.COUNTRY_KEYS:
        links = {(place["city"], place["postcode"]): place for place in place_links(country)["places"]}
        for _ in range(200):
            home = common.home(a_context(a_person(rng, country), country))
            if home.special == common.MILITARY_MAIL:
                assert home.area == common.NOWHERE and not home.quarter
                continue
            link = links[home.place["city"], home.place["postcode"]]
            assert (home.area.region, home.area.county, list(home.area.quarters)) == (link["region"], link["county"], link["quarters"])
            assert home.quarter in ("", *home.area.quarters) or country == "MX" and home.extra == f", Col. {home.quarter.removeprefix('colonia ')}"
            assert not home.special or not home.quarter
    ohio = common.area("US", {"city": "Columbus", "postcode": "43215", "region": "OH"})
    assert (ohio.region, ohio.code, ohio.county) == ("Ohio", "OH", "Franklin County")
    milan = common.area("IT", next(place for place in POOLS["IT"]["place"] if place["city"] == "Milano"))
    assert (milan.region, milan.code) == ("Lombardia", "MI")  # a region with the codes of its provinces: the code of the place
    lille = common.area("FR", next(place for place in POOLS["FR"]["place"] if place["city"] == "Lille"))
    assert (lille.region, lille.around, lille.county) == ("Nord", ("Hauts-de-France",), "arrondissement de Lille")
    with pytest.raises(KeyError):
        common.area("US", {"city": "Nowhere", "postcode": "00000", "region": "OH"})


@pytest.mark.parametrize("country", taxonomy.COUNTRY_KEYS)
def test_every_place_of_the_pool_has_a_link_with_a_region_of_the_list(country):
    record, asked = place_links(country), wide_pools.link_places(country)
    names, codes = set(wide_pools.region_names(country)), set(wide_pools.region_codes(country))
    assert {(place["city"], place["postcode"]) for place in record["places"]} == {(place["city"], place["postcode"]) for place in asked}
    assert all(place["region"] in names for place in record["places"]) and record["counts"]["region_unlisted"] == 0
    assert set(record["regions"]["codes"]) == codes and set(record["regions"]["codes"].values()) <= names
    assert all(set(around) <= names for around in record["regions"]["around"].values())
    for place in record["places"]:
        assert len(place["quarters"]) <= wide_pools.MAX_QUARTERS and place["city"] not in (place["county"], *place["quarters"])
        assert all(len(name) >= taxonomy.MIN_FREE_MATCH_LENGTH for name in (*place["quarters"], *([place["county"]] if place["county"] else [])))
    assert wide_pools.is_complete(record, common.PLACE_LINKS, country)
    assert wide_pools.checked_links(country, record["prompts"]) == {key: record[key] for key in ("regions", "places", "counts")}  # --recheck changes nothing


def test_the_checks_of_the_place_links_keep_what_fits_the_lists():
    """The checks of the builder on answers of the model: a region of a code is the name of the code, a county of another level, a quarter with
    the name of the town and a town that was not asked are left out, and the corrections of a reader are applied."""
    asked = wide_pools.link_places("US")[0]
    regions = {"stratum": wide_pools.REGIONS, "prompt": "p", "answer": [
        {"kind": "code", "value": asked["region"], "inside": ["New York"]}, {"kind": "code", "value": "ZZ", "inside": ["New York"]},
        {"kind": "code", "value": "OH", "inside": ["Ohio", "Texas"]}, {"kind": "name", "value": "New York", "inside": ["New York", "Narnia"]}]}
    places = {"stratum": wide_pools.PLACES, "prompt": "p", "answer": [
        {"city": asked["city"], "postcode": asked["postcode"], "region": "New Jersey", "county": "Orleans Parish", "quarters": ["Harlem", asked["city"], "Harlem", "Soho"]},
        {"city": asked["city"], "postcode": asked["postcode"], "region": "New York", "county": "", "quarters": []},
        {"city": "Gotham", "postcode": "00000", "region": "New York", "county": "", "quarters": []}]}
    links = wide_pools.checked_links("US", [regions, places])
    assert links["regions"] == {"around": {"New York": []}, "codes": {asked["region"]: "New York"}}
    assert links["places"] == [{"city": asked["city"], "postcode": asked["postcode"], "region": "New York", "county": "", "quarters": ["Harlem"]}]
    assert links["counts"]["region_differs_from_code"] == 1 and links["counts"]["dropped"] == {"county:not_the_level": 1, "place:not_asked_or_repeat": 2, "region:code": 2}
    # the regions of Québec are below the first level: the links name nothing around them, and every home lies in the province (common.WHOLE_KEY_REGION)
    assert place_links("QC")["regions"]["around"] == {name: [] for name in wide_pools.region_names("QC") if name != common.WHOLE_KEY_REGION["QC"]}
    montreal = common.area("QC", next(place for place in POOLS["QC"]["place"] if place["city"] == "Montréal"))
    assert (montreal.region, montreal.around) == ("Montréal", ("Québec",))
    assert not place_links("PT")["regions"]["around"]["Lisboa"] and place_links("PT")["regions"]["around"]["Faro"] == ["Algarve"]
    granby = next(place for place in place_links("QC")["places"] if place["city"] == "Granby")
    assert (granby["region"], granby["county"]) == ("Estrie", "MRC de La Haute-Yamaska")  # the answer gave the region of before 2021
    assert not any(place["county"] for place in place_links("BE")["places"])  # the level is not used: 3 of 10 answers were out of date
    prompt = wide_pools.places_prompt("US", [asked])
    assert f'{asked["city"]} | {asked["postcode"]} | {asked["region"]}' in prompt and "Ohio; Oklahoma" in prompt and "Cook County" in prompt
    assert 'always ""' in wide_pools.places_prompt("BR", wide_pools.link_places("BR")[:1])  # no level between the town and the state
    assert "OH; OK" in wide_pools.regions_prompt("US") and "Codes: none" in wide_pools.regions_prompt("FR")


def test_the_way_of_a_street_line_is_the_same_in_every_address_value_of_a_person():
    """Italy writes "Via Roma 10" and "Via Roma, 10": the full address, the street line and the line with its unit of one person have one way."""
    rng, ways = random.Random(14), Counter()
    for _ in range(300):
        _, values = address_values(rng, "IT", "form")
        if "street_address_line" in values:
            line = values["street_address_line"].value
            ways["{street}, {number}" if re.search(r", \d", line) else "{street} {number}"] += 1
            assert json.loads(values["street_address_line"].style)[0] == json.loads(values["postal_address_full"].style)[0] == json.loads(values["address_unit"].style)[0]
    assert min(ways.values()) > 60


# ---- the age of the person ----

# The rules of the age, written again here. A value of an entity type of the left side is not made for a person under the age in years.
MIN_AGE = {
    "marital_status": 16, "occupation_or_job_title": 16, "employment_status": 16, "security_clearance_or_military_status": 16, "trade_union_membership": 16,
    "political_party_membership": 16, "payment_default_status": 16, "family_composition": 16, "date_of_employment": 16, "email_address_work": 16,
    "phone_extension": 16, "salary_or_income": 16, "balance_or_debt": 16, "tax_or_asset_fact": 16, "degree_or_qualification": 17, "credit_score": 18,
    "pregnancy_or_reproductive_status": 14, "sexual_orientation_term": 14, "fax_number": 16, "legal_capacity_status": 18, "benefit_received": 18,
    "care_or_custody_facility_name": 18, "medication_dose": 12, "person_signature_block": 12, "religion_or_belief": 6,
}
# The age from which the law of the country answers an offence of a child: the column "reduced age" of the table of the Wikipedia article "Age of
# criminal responsibility", read on 2026-11-25 (US: the federal age; GB: England, Wales and Northern Ireland; AR: 14 since February 2026).
CRIMINAL_AGE = {"US": 11, "GB": 10, "IE": 12, "AU": 10, "CA": 12, "QC": 12, "FR": 13, "BE": 12, "CH_FR": 10, "CH_DE": 10, "ES": 14, "MX": 12, "AR": 14, "CO": 14,
                "DE": 14, "AT": 14, "IT": 14, "PT": 12, "BR": 12}
TITLE_AGE, UNIVERSITY_AGE, AIRLINE_CHILD_AGE = 16, 17, 12
TITLE_BEFORE_NAME = re.compile(r"(?:^|\s)(?:Mr|Mrs|Ms|Miss|MR|MRS|MS|MISS|M|M\.|Mme|MME|Mlle|MLLE|Madame|Monsieur|Sr\.|Sra\.|señor|señora|Herr|Herrn|Frau|Sig\.|Sig\.ra|"
                               r"signor|signora|senhor|senhora)\s$")
# country -> (the number in the name of a school class, the age at which a pupil starts class 1 minus one): the classes with a number
NUMBERED_CLASSES = {"GB": (r"Year (\d+)", 4), "AU": (r"Year (\d+)", 5), "US": (r"(\d+)(?:st|nd|rd|th) grade", 5), "CA": (r"Grade (\d+)", 5), "DE": (r"(\d+)\. Klasse", 5),
                    "AT": (r"(\d+)\. Klasse", 5), "PT": (r"(\d+)\.º ano", 5), "FR": (r"(\d)e", None)}
FRENCH_CLASSES = {"6": 11, "5": 12, "4": 13, "3": 14}
AGE_BANDS = {"baby": (30, 729), "2 to 5": (2 * 366, 6 * 365 - 1), "6 to 11": (6 * 366, 12 * 365 - 1), "12 to 15": (12 * 366, 16 * 365 - 1), "16 to 17": (16 * 366, 18 * 365 - 1)}
AGE_DRAWS = 300
OWN_MODULES = ("contact", "pooled")
OWN_TYPES = [type_id for type_id, function in makers.MAKERS.items() if getattr(function, "func", function).__module__.rsplit(".", 1)[1] in OWN_MODULES]


def broken_age_rules(type_id: str, context: Context, made: makers.Made) -> list[str]:
    """The rules of the age that a value breaks."""
    age, country, found = common.age_in_years(context), context.country, []
    if age < MIN_AGE.get(type_id, 0):
        found.append(f"made for a person under {MIN_AGE[type_id]}")
    if type_id == "offence_or_charge" and age < CRIMINAL_AGE[country]:
        found.append("an offence under the age of criminal responsibility")
    if type_id == "person_initials" and made.format == "given name + initial (court and news style)" and age < CRIMINAL_AGE[country]:
        found.append("a defendant under the age of criminal responsibility")
    if type_id == "religion_admin_code" and country == "DE" and age < 16:
        found.append("a church-tax code of a payslip for a person under 16")
    if type_id == "school_class_or_year":
        if age > 20 or age < 3 and country not in ("PT", "BR"):  # a day nursery is a class of the lists of Portugal and Brazil
            found.append("a school class for a person who is no pupil")
        pattern, offset = NUMBERED_CLASSES.get(country, ("(?!)", 0))
        number = re.fullmatch(pattern, made.value)
        if number:
            start = FRENCH_CLASSES[number[1]] if offset is None else int(number[1]) + offset
            if not 0 <= age - start <= 2:
                found.append(f"the class {made.value} for a person of {age} years")
    if type_id == "school_or_university_name" and age < UNIVERSITY_AGE and made.value in universities(context.lang, country):
        found.append("a university for a person under 17")
    if taxonomy.ENTITY[type_id].label_class == "PERSON_NAME" and age < TITLE_AGE and TITLE_BEFORE_NAME.search(made.text[:made.start]):
        found.append("a title before the name of a person under 16")
    if made.format == "airline reservation" and (made.text.removeprefix(made.value).strip() in ("MSTR", "MISS")) != (age < AIRLINE_CHILD_AGE):
        found.append("the airline title does not fit the age")
    return found


@functools.cache
def universities(language: str, country: str) -> frozenset[str]:
    lists = [wide_pools.read_scope(scope)["lists"].get("school_or_university_name", {"entries": []}) for scope in (language, country)]
    return frozenset(entry["value"] for found in lists for entry in found["entries"] if entry["stratum"] == "higher")


@pytest.mark.parametrize("country", taxonomy.COUNTRY_KEYS)
def test_values_fit_the_age_of_a_child(country):
    """Children of each age band, 300 draws per entity type of the contact and the pool module: no value breaks a rule of the age. Before, a
    child of 4 was in "Year 11" at a university, with "Mr" before the name and a charge."""
    language, today = LANGUAGE_OF[country], datetime.date(2026, 11, 24)
    wrong, made_count = Counter(), 0
    for type_id in OWN_TYPES:
        if not makers.serves(type_id, country, language):
            continue
        for band, age_days in AGE_BANDS.items():
            rng = random.Random(f"age {type_id} {country} {band}")
            for index in range(AGE_DRAWS):
                context = Context(language, country, ("prose", "form", "csv")[index % 3], a_person(rng, country, age_days, today), POOLS[country], today)
                try:
                    made = makers.make(type_id, rng, context)
                except makers.Unfit:
                    continue
                made_count += 1
                for problem in broken_age_rules(type_id, context, made):
                    wrong[type_id, band, problem] += 1
    assert not wrong and made_count > 10_000, dict(wrong)


def test_the_rules_of_the_age_find_what_they_look_for():
    child = a_context(Person("Leo", "Hall", "M", datetime.date(2022, 9, 1), PERSON.birth_place), "GB")  # four years old
    assert broken_age_rules("school_class_or_year", child, makers.inside("Year group: Year 11", "Year 11", "GB", "Year group"))
    assert not broken_age_rules("school_class_or_year", child, makers.inside("Year group: Reception", "Reception", "GB", "Year group"))
    assert broken_age_rules("person_family_name", child, makers.inside("Mr Hall", "Hall", "surname after a title", "Mr"))
    assert broken_age_rules("school_or_university_name", child, makers.whole("University of Oxford", "GB", "School"))
    assert broken_age_rules("offence_or_charge", child, makers.inside("Charge: theft", "theft", "en", "Charge")) and broken_age_rules(
        "marital_status", child, makers.inside("Marital status: married", "married", "en", "Marital status"))
    with pytest.raises(makers.Unfit):
        makers.make("offence_or_charge", random.Random(0), child)
    assert makers.make("school_class_or_year", random.Random(0), child).value in ("Nursery", "Reception")
    assert broken_age_rules("legal_capacity_status", child, makers.inside("Status: under guardianship", "under guardianship", "en", "Status"))
    assert broken_age_rules("medication_dose", child, makers.inside("Dose: 300 mg", "300 mg", "en", "Dose"))
    for type_id in ("fax_number", "legal_capacity_status", "benefit_received", "care_or_custody_facility_name", "medication_dose", "person_signature_block",
                    "religion_or_belief"):  # before, each of these was made for a child of four years
        for seed in range(20):
            with pytest.raises(makers.Unfit):
                makers.make(type_id, random.Random(seed), child)


def test_the_ages_of_criminal_responsibility_are_those_of_the_source():
    assert common.CRIMINAL_AGE == CRIMINAL_AGE and set(CRIMINAL_AGE) == set(taxonomy.COUNTRY_KEYS)
    assert all(common.criminal_age(country) == age for country, age in CRIMINAL_AGE.items())


def test_a_firm_of_a_trade_is_named_by_whole_words():
    """wide_fix2_dry-fr-000002: the voicemail of an internet provider showed the website of "Textiles Techniques Delmas SAS". A part of a word
    made a technology firm of a solicitor (Webb), a plumber (Weber), a society (francophone), a school and an information centre."""
    technology, cars, travel = common.COMPANY_TRADES["software"], common.COMPANY_TRADES["automotive"], common.COMPANY_TRADES["travel"]
    for name in ("Textiles Techniques Delmas SAS", "Tanner & Webb Solicitors", "Weber Sanitär AG", "Sligo Citizens Information Centre",
                 "Winnipeg Francophone-Anglophone Exchange Society", "Carinthia Solar Technik GmbH", "Mandurah Seniors Computer Club",
                 "Staatliche Technikerschule Weilburg", "Universidad Tecnológica de Pereira", "Asociación Civil Techo para Todos los Chicos"):
        assert not technology.search(name), name
    for name in ("Télécom Armorique SA", "Informatique Cévennes Systèmes SAS", "Lüthi Informatik AG", "Handyreparatur Smartfix", "Silverleaf Technologies, Inc.",
                 "Reparación de Móviles TecnoFix", "Vogelsang Elektronik GmbH", "Prestwick Digital Ltd"):
        assert technology.search(name), name
    assert not any(cars.search(name) for name in ("EHPAD Les Jardins d'Automne", "Résidence autonomie Les Hirondelles", "Hillcrest Garage Doors"))
    assert all(cars.search(name) for name in ("Garage Martin Auto", "Autowerkstatt Bachmann", "Automotores del Cauca S.A.", "Auto-École Permis Sûr"))
    assert not any(travel.search(name) for name in ("Hawksworth Pensions Management Limited", "Asociación Nacional de Pensionados de Colombia"))
    assert travel.search("Pensión Hostal La Concordia") and travel.search("Pension Bergblick")


def test_a_label_that_speaks_to_the_reader_is_no_column_header():
    """wide_fix2_dry-fr-000004: the CSV export of a learning platform had the column "Votre prénom"."""
    column, form = a_context(country="FR"), dataclasses.replace(a_context(country="FR"), layout="form")
    assert common.labels_for(("Votre prénom", "Prénom"), column) == ("Prénom",)
    assert common.labels_for(("Votre prénom", "Prénom"), form) == ("Votre prénom", "Prénom")
    assert common.labels_for(("Your ref.", "Ihr Zeichen"), column) == ("Your ref.", "Ihr Zeichen")  # no other label: the list stays
    assert common.labels_for(("Sujet", "Vosges"), column) == ("Sujet", "Vosges")  # whole words only


# ---- the date style of a sheet ----


def test_a_date_style_writes_order_separator_and_width():
    day = datetime.date(1987, 3, 5)
    written = {style: common.in_date_style(day, style) for style in makers.DATE_STYLES}
    assert written == {"DD/MM/YYYY": "05/03/1987", "D/M/YYYY": "5/3/1987", "DD.MM.YYYY": "05.03.1987", "D.M.YYYY": "5.3.1987", "DD-MM-YYYY": "05-03-1987",
                       "MM/DD/YYYY": "03/05/1987", "M/D/YYYY": "3/5/1987", "MM-DD-YYYY": "03-05-1987", "YYYY-MM-DD": "1987-03-05"}
    assert common.in_date_style(datetime.date(2005, 11, 24), "D.M.YYYY", short_year=True) == "24.11.05"
    with pytest.raises(makers.Unfit):
        common.in_date_style(day, common.ISO_DATE_STYLE, short_year=True)
    with pytest.raises(ValueError, match="not a date style"):
        dataclasses.replace(a_context(), date_style="DD MM YYYY")


def test_every_country_has_its_date_styles_and_a_usual_one():
    """D13: one pattern of a date in digits per sheet. The sheet draws it here; numeric_date writes it, and outside a sheet the usual pattern
    of the country without a draw."""
    day = datetime.date(1987, 3, 5)
    assert set(common.DATE_STYLE_WEIGHTS) == set(taxonomy.COUNTRY_KEYS)
    for country in taxonomy.COUNTRY_KEYS:
        reader, machine = common.date_styles_for(country), common.date_styles_for(country, "csv")
        assert set(reader) == set(machine) <= set(makers.DATE_STYLES) and all(weight > 0 for weight in reader.values())
        iso = common.ISO_DATE_STYLE
        assert machine[iso] / sum(machine.values()) >= 0.44 and reader[iso] / sum(reader.values()) == pytest.approx(0.02 if country not in ("CA", "QC") else 2 / 7)
        month_first = {style for style in reader if style.startswith("M")}
        assert month_first == (set(reader) - {iso} if country == "US" else set())
        dots = {style for style in reader if "." in style}
        assert dots == set(reader) - {iso} if country in ("DE", "AT", "CH_DE") else dots or country not in ("CH_FR", "IT")
        context = a_context(country=country)
        usual = common.numeric_date(context, day)
        assert usual == {"US": "03/05/1987", "DE": "05.03.1987", "AT": "05.03.1987", "CH_DE": "05.03.1987"}.get(country, usual)
        assert usual == common.numeric_date(context, day) and usual in {common.in_date_style(day, style) for style in reader}
        for style in reader:
            assert common.numeric_date(dataclasses.replace(context, date_style=style), day) == common.in_date_style(day, style)


# ---- the keys of a sheet ----


@pytest.mark.parametrize("style", ("snake", "camel"))
def test_the_keys_of_a_sheet_have_one_language(style):
    """The lead's decision D18. Pilot 3: 59.6% of the files of another language with keys showed full_name beside comarca, because a list
    with keys of one language only gave them to every sheet (`english or local if english_keys else local or english`). Now a sheet with
    English keys takes English keys only (of the list, else of the labels of the same field in English), and a sheet with keys of the
    document language takes no English key of the list."""
    english = common._english_keys()
    for language in ("fr", "es", "de", "it", "pt"):
        for country in taxonomy.LANGUAGE_COUNTRIES[language]:
            for type_id in ("person_full_name", "date_of_birth_numeric", "person_given_name", "ipv6_address", "generic_api_key", "city", "marital_status"):
                labels = common.field_labels(type_id, language, country)
                of_the_list = {makers.labels_in_style([label], "snake")[0] for label in labels if common._is_key(label)} & english
                in_english = set(common.shown_labels(labels, "", style, True, common.english_labels(type_id)))
                local = set(common.shown_labels(labels, "", style, False))
                allowed = of_the_list | {makers.labels_in_style([label], "snake")[0] for label in common.english_labels(type_id)}
                assert in_english and {makers.labels_in_style([key], "snake")[0] for key in in_english} <= allowed, (type_id, country, in_english)
                assert local and not {makers.labels_in_style([key], "snake")[0] for key in local} & english, (type_id, country, local)
    spanish = common.field_labels("person_full_name", "es", "ES")
    assert common.shown_labels(spanish, "", "snake", True) == ("full_name",) and common.shown_labels(spanish, "", "snake", False) == ("nombre_completo",)
    # a list of English keys only: a sheet with keys of the document language does not hold the field; no fall-back to the other language
    assert common.shown_labels(("api_key", "apiKey"), "", style, True) == makers.labels_in_style(("api_key",), style)
    assert common.shown_labels(("api_key", "apiKey"), "", style, False) == ()
    # a list without a key: a key of the words of a short label of the document language, and the English key from the English labels
    assert common.shown_labels(("Pays", "Pays de résidence habituelle du titulaire"), "", "snake", False) == ("pays",)
    assert common.shown_labels(("Pays", "Pays de résidence habituelle du titulaire"), "", "snake", True) == ()
    assert common.shown_labels(("Pays", "Pays de résidence"), "", "snake", True, ("Country", "Country of residence", "Country name")) == (
        "country", "country_of_residence", "country_name")
    assert common.shown_labels(("Clé API", "API key", "api_key"), "", "snake", False) == ("cle_api",)  # a label in English words makes an English key
    assert common.shown_labels(("Adresse IP", "IP", "client_ip"), "", "snake", False) == ("adresse_ip", "ip")
    # an acronym is the same key in every language: a national number without an English name keeps its acronym in a file with English keys
    assert common.shown_labels(("Numéro de sécurité sociale", "NIR", "num_secu"), "", "snake", True) == ("nir",)
    assert not common._makes_a_key("N. cliente") and not common._makes_a_key("Calle, número, piso y departamento") and common._makes_a_key("Né(e) le")
    # the labels of the same field in English: of the type, or of the types of the same kind of the English-speaking countries
    assert "full_name" in common.english_labels("person_full_name") and common.english_labels("fr_nir") == ()
    of_english_phones = {label for type_id in ("phone_us", "phone_gb", "phone_ie", "phone_au", "phone_ca") for labels in common._type_labels("en")[type_id].values()
                         for label in labels}
    assert common.english_labels("phone_fr") and set(common.english_labels("phone_fr")) == of_english_phones


def test_field_label_gives_a_key_of_the_key_language_or_is_unfit():
    """D18 over the makers: 12 draws of every served type of this file's modules in a file of another language, with English keys and with
    keys of the document language. No key holds a word of the other language (a word of both, as "ip" or "email", is of no language)."""
    word, vocabulary = re.compile(r"[a-z]+"), {}
    for language in LANGUAGES:
        vocabulary[language] = set()
        for by_country in common._type_labels(language).values():
            for labels in by_country.values():
                for label in labels:
                    if common._starts_a_key(label) and (language == "en" or not common._is_key(label)):  # the lists of another language hold English keys too
                        vocabulary[language] |= set(word.findall(makers.labels_in_style([label], "snake")[0]))
    wrong, made_count = Counter(), 0
    for type_id in ("person_full_name", "city", "nationality_or_citizenship", "marital_status", "date_of_birth_numeric", "date_event", "country", "gender_or_sex",
                    "postal_address_full", "employment_status", "email_address_personal", "company_name", "region_or_state", "religion_or_belief"):
        for country in ("FR", "ES", "DE", "IT", "BR", "QC", "CH_DE"):
            language = LANGUAGE_OF[country]
            for english_keys in (True, False):
                for index in range(12):
                    rng = random.Random(f"key language|{type_id}|{country}|{index}")
                    context = dataclasses.replace(a_context(a_person(rng, country), country), layout="json", label_style="snake", english_keys=english_keys,
                                                  document_type="hr_staff_export" if "hr_staff_export" in taxonomy.DOCUMENT else "")
                    try:
                        made = makers.make(type_id, rng, context)
                    except makers.Unfit:
                        continue
                    made_count += 1
                    words = set(word.findall(made.cue))
                    other = (vocabulary[language] - vocabulary["en"]) if english_keys else (vocabulary["en"] - vocabulary[language])
                    wrong[type_id, country, english_keys, made.cue] += bool(words & other)
    assert made_count > 1500 and not +wrong, +wrong


def test_a_field_label_of_a_role_stands_only_in_a_document_type_with_that_role():
    """Reading of round 3: "Kontaktperson" over the account holder of an energy bill and over the guest of a hotel. The German list of a full
    name holds the labels of a contact person; 28 of 3,000 sheets showed one in a document type whose scene names no contact."""
    labels = common.field_labels("person_full_name", "de", "DE")
    assert {"Kontaktperson", "Ansprechpartner"} <= set(labels)
    for document_type in ("utilities_energy_bill", "travel_hotel_registration", "public_disabled_badge_application"):
        shown = common.shown_labels(labels, document_type, "words")
        assert shown and not {"Kontaktperson", "Ansprechpartner"} & set(shown), document_type
        assert not common.fits_document("Kontaktperson", document_type) and common.fits_document("Name", document_type)
    with_contact = next(document_type for document_type in taxonomy.SCENE if "contact" in common._scene_text(document_type).casefold()
                        and common.fits_domain("Kontaktperson", taxonomy.DOCUMENT[document_type].domain))
    assert "Kontaktperson" in common.shown_labels(labels, with_contact, "words") and common.fits_document("Kontaktperson", "")


def test_a_sheet_shows_no_label_that_names_a_way_of_writing():
    """Reading of round 3: "Data di nascita estesa" on a hotel card; 37 of 3,000 sheets held such a label ("Geburtsdatum ausgeschrieben")."""
    assert common.shown_labels(("Data di nascita", "Data di nascita estesa"), "", "words") == ("Data di nascita",)
    assert common.shown_labels(("Geburtsdatum ausgeschrieben", "Geboren am"), "", "snake") == ("geboren_am",)
    assert common.shown_labels(("Fecha de nacimiento (en letras)",), "", "words") == ("Fecha de nacimiento (en letras)",)  # the list holds no other label
    assert common.shown_labels(("Chiave pubblica estesa del wallet", "xpub"), "", "words") == ("Chiave pubblica estesa del wallet",)  # an extended key is no way of writing


def test_a_document_of_trade_names_a_firm_and_a_document_about_work_no_club():
    """Reading of round 3: a high school as the maker of a product, a chess club with a VAT number as the company of a directory profile, an
    old boys' association on a benefit claim. The company pool holds schools, clubs, charities and offices beside the firms."""
    for name, firm in (("Bannockburn High School", False), ("Longridge Chess Club", False), ("Schachklub Wolfsberg 1948", False), ("Ruderclub Favorite Hammonia", False),
                       ("Plattenleger Schmid", True), ("Gruppo Santoro Holding S.p.A.", True), ("Hospital e Maternidade São Lucas Ltda.", True),
                       ("Marsden Family Butchers", True), ("Questura di Ancona", False)):
        assert common._is_firm(name) == firm, name
    for country in ("GB", "DE", "IT", "FR", "ES", "BR"):
        language = LANGUAGE_OF[country]
        pool = POOLS[country]["company"]
        schools = {name for name in pool if re.search(r"school|(?<!fahr)schulen?\b|scuola|école|escuela|\bescola\b|colegio", name, re.IGNORECASE) and not common._LEGAL_FORM.search(name)}
        clubs = {name for name in pool if common._MEMBERS_BODY.search(name) and not common._LEGAL_FORM.search(name)}
        assert schools and clubs, country
        trade, work, private = (set(common.companies_for(in_document(language, country, a_document_of(domain)))) for domain in ("retail", "hr", "family"))
        assert len(trade) >= 150 and not trade & (schools | clubs), (country, sorted(trade & (schools | clubs)))
        assert schools - clubs <= work and not work & clubs, country
        assert private == {name for name in pool if not common.names_its_owner(name, *common.pool_names(POOLS[country]))}  # no firm with the name of its owner (D28)


# ---- the firms of each trade ----


@pytest.mark.parametrize("country", taxonomy.COUNTRY_KEYS)
def test_every_trade_has_fifteen_firms_in_every_country(country):
    """wide_fix2_dry-it-000002: a country pool held 2 to 7 technology firms, so a phone bill showed the staff mailbox of a software firm."""
    seen = set()
    for trade in common.TRADES:
        firms = common.trade_firms(country, trade)
        assert len(firms) >= wide_pools.MIN_TRADE_FIRMS and not seen & set(firms), (trade, len(firms))
        assert not [name for name in firms if wide_pools.firm_fault(name, country)]
        seen |= set(firms)
    for domain, trade in common.TRADE_OF_DOMAIN.items():
        context = dataclasses.replace(a_context(country=country), document_type=a_document_of(domain))
        named = common.companies_for(context)
        assert len(named) >= wide_pools.MIN_TRADE_FIRMS and set(common.trade_firms(country, trade)) <= set(named)
        assert all(name in common.trade_firms(country, trade) or common.COMPANY_TRADES[domain].search(name) for name in named)
    phone_bill = dataclasses.replace(a_context(country=country), document_type="telecom_itemised_bill")
    assert not set(common.companies_for(phone_bill)) & set(common.trade_firms(country, "software"))


def test_the_checks_of_the_trade_firms_drop_real_brands_and_firms_of_one_person():
    prompts = [{"stratum": common.TRADE_FIRMS, "prompt": "p", "answer": [
        {"trade": "telecom", "names": ["Telefonia Valdarno S.r.l.", "Vodafone Italia", "Telefonia Valdarno S.r.l.", "Ottica Dott. Bianchi", "Tel"]},
        {"trade": "pharmacy", "names": ["Farmacia Don Ernesto", "Farmacia del Corso"]}]}]
    checked = wide_pools.checked_firms("IT", prompts)
    assert checked["names"]["telecom"] == ["Telefonia Valdarno S.r.l."] and checked["names"]["pharmacy"] == ["Farmacia del Corso"]
    assert checked["counts"]["dropped"] == {"real_brand": 1, "duplicate": 1, "person": 2, "shape": 1}
    assert not wide_pools.is_complete({**checked}, common.TRADE_FIRMS, "IT") and set(wide_pools.TRADE_KINDS) == set(common.TRADES)


def test_the_reads_for_agreement_are_reads_of_the_makers():
    """A sheet builder skips these reads when it puts sources on the sheet: each one is a read that a maker registered (makers.AFTER)."""
    for reader, sources in common.AGREEMENT_READS.items():
        assert set(sources) <= set(makers.AFTER[reader]), reader
    assert "medication_name" in makers.AFTER["medication_dose"] and "medication_name" not in common.AGREEMENT_READS["medication_dose"]


def test_a_key_shows_one_language_or_none():
    """The lead's decision D18: one sheet has one key language. The sheet builder asks which language a key shows and takes no value whose
    key shows the other one. A key shows the language of the document when it holds a word that only the labels in words of that
    language say, English when it holds a word that only the English lists say, and none when it is an acronym of the lists, a tag of a
    syntax or a word of both (round 3: cod_postal beside user_id in one record)."""
    assert common.key_language("fecha_nacimiento", "es") == "es" and common.key_language("fechaNacimiento", "es") == "es"
    assert common.key_language("date_of_birth", "es") == common.key_language("dateOfBirth", "de") == common.ENGLISH
    assert common.key_language("cod_postal", "pt") == "pt" and common.key_language("user_id", "pt") == common.ENGLISH
    assert common.key_language("nir", "fr") == "" and common.key_language("email", "de") == "" and common.key_language("PID-5", "fr") == ""
    assert common.key_language("", "fr") == "" and common.key_language("†", "de") == ""
    # C12 of the gate of wave 2: "version" (es) and "ean" (pt) were keys of the document language. A word that English writes the same and an
    # acronym inside a label tell no language; a key with a word of the language beside them still does.
    assert common.key_language("version", "es") == common.key_language("ean", "pt") == common.key_language("ean", "fr") == common.key_language("role", "fr") == ""
    assert common.key_language("codigo_ean", "pt") == "pt" and common.key_language("numero_siret", "fr") == "fr" and common.key_language("version_date", "es") == common.ENGLISH
    for language in ("fr", "es", "de", "it", "pt"):
        local, _, acronyms = common._key_vocabulary(language)
        assert not local & acronyms and not local & common.SAME_IN_ENGLISH, language
    assert common.key_language("date_of_birth", "en") == "" and common.key_language("fecha_nacimiento", "en") == ""  # a document in English has one key language


# ---------- round 4, the reading of 60 sheets by a fresh reader (results/logs/wide_fix4/sheet-reader-1) ----------

def test_a_label_with_a_role_word_needs_the_role_in_the_scene_of_the_document():
    """Sheet reading of round 4: "Cardholder" and "Employer name" on a boarding pass, "Líquido a percibir" (a line of a payslip) on an
    investor questionnaire; 81 of 1,637 forms, tables and files of the plan held such a label. A label that names the person or the firm
    by a role stands only in a document whose scene has the role."""
    fits = common.fits_document
    assert not fits("Cardholder", "travel_boarding_pass") and fits("Cardholder", "payments_card_receipt")
    assert not fits("cardholderName", "payments_epc_qr_payload")  # the payee of a credit transfer holds no card
    assert not fits("Employer name", "travel_boarding_pass") and fits("Employer name", "payroll_payslip") and fits("Employer name", "banking_loan_application")
    assert not fits("Customer name", "banking_statement") and fits("Customer name", "retail_order_confirmation")
    assert not fits("Patient name", "hr_onboarding_sheet") and fits("Patient name", "health_intake_form")
    assert not fits("Applicant name", "banking_iso20022_file") and fits("Applicant name", "banking_loan_application")
    assert not fits("Líquido a percibir", "investment_suitability_questionnaire") and fits("Líquido a percibir", "payroll_payslip")
    assert all(fits(label, "travel_boarding_pass") for label in ("Name", "Surname, First name", "Company name"))
    # "Current medications" beside the prescribed line of a prescription: the label of the long-term drugs of a person
    assert not fits("Current medications", "pharmacy_prescription") and fits("Current medications", "health_intake_form") and fits("Medication", "pharmacy_prescription")
    assert common.scene_says(re.compile("boarding"), "travel_boarding_pass") and not common.scene_says(re.compile("employ"), "travel_boarding_pass")
    assert common.scene_says(re.compile("anything"), "")  # a value that is made outside a sheet


def test_a_wrong_label_of_a_list_is_no_label_of_the_type():
    """Sheet reading of round 4: "Denominazione" (the name of a company) over the name of a patient, "SIN" in a French document of Quebec."""
    assert "Denominazione" not in common.field_labels("person_full_name", "it", "IT") and "Denominazione" in common.field_labels("company_name", "it", "IT")
    assert not any(re.search(r"\bSIN\b", label, re.IGNORECASE) for label in common.field_labels("ca_sin", "fr", "QC"))
    assert "NAS" in common.field_labels("ca_sin", "fr", "QC") and "SIN" in common.field_labels("ca_sin", "en", "CA")


def test_a_document_about_goods_names_no_service_firm():
    """Sheet reading of round 4: a hair salon as the maker of a product with a model number and an EAN."""
    for country in ("DE", "FR", "ES", "GB"):
        sheet = dataclasses.replace(a_context(country=country), document_type="retail_product_data_sheet")
        makers_of_goods, firms = common.companies_for(sheet), common.companies_for(dataclasses.replace(sheet, document_type="retail_complaint_form"))
        assert len(makers_of_goods) >= 20 and set(makers_of_goods) < set(firms), country
        assert not any(common._SERVICE_FIRM.search(name) for name in makers_of_goods) and any(common._SERVICE_FIRM.search(name) for name in firms)
    assert "Friseursalon Haarscharf" in POOLS["DE"]["company"]
    assert "Friseursalon Haarscharf" not in common.companies_for(dataclasses.replace(a_context(country="DE"), document_type="retail_product_data_sheet"))


def test_labels_that_the_second_sheet_reader_of_round_4_named_are_gone():
    """Sheet reading of round 4 (results/logs/wide_fix4/sheet-reader-2/notes.json): "Date de naissance en lettres : 3 août 1982" (no form asks
    for the birth date in letters) and "DOB: 19/09/76" on a Portuguese form. wide_pools.REVIEWED_OUT_LABELS holds both; the lists were
    checked again."""
    for country in ("FR", "BE", "CH_FR", "QC"):
        labels = common.field_labels("date_of_birth_written", "fr", country)
        assert "Date de naissance en lettres" not in labels and "Date de naissance" in labels and len(labels) >= 4, country
    labels = common.field_labels("date_of_birth_numeric", "pt", "PT")
    assert "DOB" not in labels and "Data de nascimento" in labels and len(labels) >= 4
    labels = common.field_labels("bank_account_ch", "de", "CH_DE")  # the postal account of PostFinance over the IBAN of any bank
    assert "PC-Konto" not in labels and "IBAN" in labels and len(labels) >= 4
