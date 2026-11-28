"""Joint tests of package health-ids (build round 5, wave 3) and of package ids-2 (the step before gate G4): they need the field labels of
the label run of the lead (rule C11) or a list of another package. They may be red in the wave; the lead runs them at the gate.

What they waited for, and have since gate G3:
- the label run (`wide_pools --types field_labels`): a maker of government.py is served only where its entity type has field labels. The
  eleven types of HEALTH_ROUND_5 had none before it;
- the labels of healthcare_visit_number asked again: build round 5 reduced the type to the number of a visit, and the lists of before
  held the labels of the numbers that left it (an accession, a specimen, a prescription, an authorisation, a referral). Since the label
  recheck every country has labels of a visit (test_the_number_of_a_visit_has_labels_of_a_visit_in_the_six_languages).

What they still wait for:
- one more label run of the lead (decision 13 of gate G3): an English label of a lab report number
  (test_every_kind_of_a_number_has_a_written_label_in_every_country[order_accession_specimen_or_report_number]);
- package lists-2 (taxonomy.py): visa_number in MUST_HOLD of immigration_visa_page_scan (decision 11 of gate G3), and the number of a
  visit out of the lists of the four pharmacy document types (the last two tests).
"""

import datetime
import random
import re
from collections import Counter

import pytest

from piily.synth import makers, taxonomy, wide_sheets
from piily.synth.makers import Context, Person, common, government
from piily.synth.train_sheets import load_pools

makers.load_all()

POOLS = load_pools()
LANGUAGE = {country: language for language, countries in taxonomy.LANGUAGE_COUNTRIES.items() for country in countries}
# The entity types of package health-ids that have a maker (status ready or shape_only).
HEALTH_ROUND_5 = ("order_accession_specimen_or_report_number", "prescription_number", "imaging_study_identifier", "patient_billing_account_number",
                  "health_authorisation_or_referral_number", "vaccination_certificate_identifier", "fhir_patient_reference_id", "health_id_other_country",
                  "ar_obra_social_affiliate_number", "donor_or_transplant_registry_number", "disability_card_number")
CARRIED_IN_SYNTAX = ("fhir_patient_reference_id",)  # on a prose layout the value stands in a reference or a quoted field, whose start is the cue
PATIENT_WORD = re.compile(r"patient|pacient|pazient|utente|doente", re.IGNORECASE)
CLAIM_WORD = re.compile(r"claim|sinistr|siniestro|reclam|schaden|leistungsfall|reembolso|remboursement", re.IGNORECASE)
# A field label that names another number of a patient than the number of a visit (the six languages).
OTHER_PATIENT_NUMBER = re.compile(
    r"accession|eingang|accettazione|specimen|sample|prélèvement|échantillon|muestra|probe|campione|amostra|prescription|\brx\b|ordonnance|receta|rezept|"
    r"ricetta|prescrizione|receita|prescrição|authori[sz]ation|autorisation|autorización|genehmigung|autorizzazione|autorização|senha|referral|volante|"
    r"überweisung|impegnativa|credencial|guia|orden\b|order|requisi|pedido|dossier patient|abrechnung", re.IGNORECASE)
DRAWS = 1000
# The kinds of number of the types whose kinds a field label must name (government.NAMED_KINDS).
KINDS = {entity_id: tuple(kind for kind in government.NUMBER_LABELS[entity_id] if kind != "-") for entity_id in government.NAMED_KINDS}
# The real labels of these types that name no kind or two kinds: the maker uses none of them.
NAMES_NO_KIND = {
    "order_accession_specimen_or_report_number": {"N° de dossier de laboratoire", "Probennummer/Auftragsnummer"},
    "imaging_study_identifier": set(),
    "health_authorisation_or_referral_number": {"N° de référence de la demande", "N.º da requisição"},
}
SCHENGEN_COUNTRIES = ("FR", "BE", "CH_FR", "CH_DE", "ES", "DE", "AT", "IT", "PT")  # the project countries whose visa has the uniform sticker


def countries_of(entity_id: str) -> tuple[str, ...]:
    return taxonomy.ENTITY[entity_id].countries or taxonomy.COUNTRY_KEYS


def a_context(rng: random.Random, country: str, layout: str, entity_id: str = "") -> Context:
    """A document of the country about an adult who is old enough for the entity type (a PAMI number from 60 years)."""
    pool, today = POOLS[country], datetime.date(2025, 6, 1)
    sex = rng.choice("FM")
    birth = today - datetime.timedelta(days=rng.randint(max(22, government.MIN_AGES.get(entity_id, 0) + 1) * 366, 30_000))
    person = Person(rng.choice(pool["given_female" if sex == "F" else "given_male"]), rng.choice(pool["surname"]), sex, birth, rng.choice(pool["place"]))
    return Context(LANGUAGE[country], country, layout, person, pool, today)


@pytest.mark.parametrize("entity_id", HEALTH_ROUND_5)
def test_a_health_type_of_round_5_has_field_labels_in_every_country_of_its_list(entity_id):
    """The label run gives every type labels in each country where it exists; the maker is then served there, in the language of the country.
    A type with several kinds of number needs a written label that fits one kind, and the id of a patient record a label that names the patient."""
    for country in countries_of(entity_id):
        labels = common.field_labels(entity_id, LANGUAGE[country], country)
        assert len(labels) >= 3 and any(not makers.KEY_LABEL.fullmatch(label) for label in labels), (entity_id, country, labels)
        assert [language for language in taxonomy.LANGUAGE_WORDS if makers.serves(entity_id, country, language)] == [LANGUAGE[country]], (entity_id, country)
        if entity_id in CARRIED_IN_SYNTAX:
            assert sum(PATIENT_WORD.search(label) is not None for label in labels) >= 2, (country, labels)


@pytest.mark.parametrize("entity_id", HEALTH_ROUND_5)
def test_coverage_of_every_country_on_every_layout_with_the_real_labels(entity_id):
    """The coverage test of tests/test_makers_registry.py for the types of this package: two draws per country and layout, none Unfit. On a
    field and a cell layout the cue is a real label; the label of a patient id names the patient; no carrier names a claim."""
    rng = random.Random(f"joint health layouts {entity_id}")
    evidence = taxonomy.ENTITY[entity_id].evidence
    for country in countries_of(entity_id):
        labels = common.field_labels(entity_id, LANGUAGE[country], country)
        for layout in taxonomy.LAYOUTS:
            for _ in range(2):
                made = makers.make(entity_id, rng, a_context(rng, country, layout, entity_id))
                labelled = layout in makers.FIELD_LAYOUTS | makers.CELL_LAYOUTS
                assert made.text.count(made.value) == 1 and not CLAIM_WORD.search(made.text) and not CLAIM_WORD.search(made.cue), (country, layout, made)
                if entity_id in CARRIED_IN_SYNTAX:
                    assert made.text == (f"{made.cue}: {made.value}" if labelled else made.cue + made.text[made.start:]) and PATIENT_WORD.search(made.cue), made
                else:
                    assert made.text == made.value and (made.cue in labels if labelled or evidence == "cue" else not made.cue), (country, layout, made)
                assert labelled or not re.fullmatch(r"[a-z0-9_]+", made.cue), (country, layout, made.cue)


@pytest.mark.parametrize("entity_id", HEALTH_ROUND_5)
def test_1000_draws_with_the_real_labels_follow_the_taxonomy(entity_id):
    """Every verified format is made (each kind of number has a real label in some country), the values differ, and the label varies. A
    label of one kind stands over that kind only: the made formats of a label that names an accession are accession formats."""
    formats, values, cues, under = Counter(), set(), Counter(), {}
    countries = countries_of(entity_id)
    rng = random.Random(f"joint health draws {entity_id}")
    for index in range(DRAWS):
        made = makers.make(entity_id, rng, a_context(rng, countries[index % len(countries)], rng.choice(taxonomy.LAYOUTS), entity_id))
        formats[made.format] += 1
        values.add(made.value)
        cues[made.cue] += 1
        under.setdefault(made.cue, set()).add(made.format)
    assert set(formats) == {taxonomy.description_of(form) for form in taxonomy.verified_formats(entity_id)}, formats
    assert len(values) > 0.8 * DRAWS and (len(cues) >= 2 or taxonomy.ENTITY[entity_id].evidence == "shape"), (len(values), cues)
    for cue, made_formats in under.items():
        for kind, words in government.NUMBER_LABELS.get(entity_id, {}).items():
            if kind != "-" and government._holds(cue, words):
                assert all(name.startswith(kind) for name in made_formats), (entity_id, cue, made_formats)
        if entity_id in government.NAMED_KINDS:  # one label, one kind: no label stands over an accession number and over a specimen number
            assert len({kind for kind in KINDS[entity_id] for name in made_formats if name.startswith(kind)}) == 1, (entity_id, cue, made_formats)


@pytest.mark.parametrize("entity_id", sorted(government.NAMED_KINDS))
def test_every_real_label_of_a_type_with_kinds_names_one_kind_at_most(entity_id):
    """Review of wave 3 (n = 300 draws per type): 48 authorisation or referral numbers and 29 lab numbers stood under a label of another
    kind, because 22 real labels held no listed word and fitted every kind ('Prior approval number' -> 'RFL-615276', 'Número de acceso' ->
    'S24-88052'). No label of the lists fits two kinds; the ones that fit none are the known ones, and each is the name of a file or of a
    request that names no kind, or it names two."""
    unused = {}
    for country in taxonomy.COUNTRY_KEYS:
        labels = common.field_labels(entity_id, LANGUAGE[country], country)
        kinds = {label: [kind for kind in KINDS[entity_id] if label in government.of_kind(entity_id, kind, labels)] for label in labels}
        assert not {label: found for label, found in kinds.items() if len(found) > 1}, (entity_id, country)
        unused.update({label: country for label, found in kinds.items() if not found})
    assert set(unused) <= NAMES_NO_KIND[entity_id], (entity_id, unused)


@pytest.mark.parametrize("entity_id", sorted(government.NAMED_KINDS))
def test_every_kind_of_a_number_has_a_written_label_in_every_country(entity_id):
    """Waits for a label of a lab report number in English (measured after the label run of gate G3: the five English countries have
    labels of an accession, a specimen and an order, and none of a report). Every other kind has a written label in each country."""
    missing = {(country, kind) for country in taxonomy.COUNTRY_KEYS for kind in KINDS[entity_id]
               if not government._labels(entity_id, country, LANGUAGE[country], kind)[1]}
    assert not missing, (entity_id, sorted(missing))


def test_the_number_of_a_visit_has_labels_of_a_visit_in_the_six_languages():
    """Waits for the labels of healthcare_visit_number to be asked again (measured before: no label of a visit in English, German and
    Italian and in Portugal). Every country then has two or more labels that name no other number of a patient, and every cue is one of them."""
    rng = random.Random("joint visit")
    for country in taxonomy.COUNTRY_KEYS:
        labels = [label for label in common.field_labels("healthcare_visit_number", LANGUAGE[country], country) if not OTHER_PATIENT_NUMBER.search(label)]
        assert len(labels) >= 2 and makers.serves("healthcare_visit_number", country, LANGUAGE[country]), (country, labels)
        for layout in ("prose", "form", "table"):
            cues = {makers.make("healthcare_visit_number", rng, a_context(rng, country, layout)).cue for _ in range(60)}
            assert cues and cues <= set(labels), (country, layout, cues)


def test_a_coherent_visa_page_of_a_schengen_state_holds_the_number_of_its_sticker():
    """Decision 11 of gate G3: 0 of 35 coherent drafts of the visa page of a Schengen state held visa_number. Measured before this step
    (n = 54 drafts): the maker gave a number in 53 of 53 tries by hand, but the fill asked for the type in 1 draft: the name and the three
    must-hold types take 4 or 5 of the 2 to 8 values of the page. Waits for package lists-2: visa_number in taxonomy.MUST_HOLD. Then every
    coherent draft holds the number, and line 2 of the zone starts with the same nine digits (the one sticker of the person)."""
    document = taxonomy.DOCUMENT["immigration_visa_page_scan"]
    assert "visa_number" in taxonomy.MUST_HOLD[document.id]
    coherent = 0
    for country in SCHENGEN_COUNTRIES:
        for seed in range(12):
            ages = wide_sheets._age_options(random.Random(seed), document)[0]
            draft = wide_sheets._Draft(random.Random(seed), wide_sheets.Quota.of(LANGUAGE[country], 100, {}), country, document, "named", POOLS[country], ages)
            draft.fill()
            if draft.coherent:
                held = draft.made[0]
                assert {"visa_number", "mrz_td2_or_visa"} <= set(held), (country, seed, sorted(held))
                number = held["visa_number"].value
                assert re.fullmatch(r"\d{9}", number) and held["mrz_td2_or_visa"].text.split("\n")[1].startswith(number), (country, seed)
                coherent += 1
    assert coherent >= 54, coherent  # measured with the type in MUST_HOLD: 119 and 125 of 180 drafts are coherent (two orders of the list)


def test_no_document_type_of_a_pharmacy_lists_the_number_of_a_visit():
    """Gate G3: the lists of four pharmacy document types named the number of a visit, and the maker refused it there. Waits for package
    lists-2, which takes the type out of these lists: a prescription, a label, a refill chat and a prior authorisation request hold the
    number of the prescription or of the authorisation. The makers have no rule for it any more (government.KIND_DOCUMENTS)."""
    listing = [document.id for document in taxonomy.DOCUMENT_TYPES if document.domain == "pharmacy" and "healthcare_visit_number" in document.entity_types]
    assert not listing, listing
    assert "healthcare_visit_number" not in government.KIND_DOCUMENTS
    for document_id in ("pharmacy_prescription", "pharmacy_dispensing_label", "pharmacy_refill_chat", "pharmacy_prior_authorisation"):
        assert "prescription_number" in taxonomy.DOCUMENT[document_id].entity_types, document_id
