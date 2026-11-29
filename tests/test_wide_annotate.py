"""Tests of the annotator pass that need no network: the prompt, the find families, the candidates, the placing of quotes, the span rules,
the find steps, the kind step with stand-ins for wide_kinds.code_kind and wide_kind_model.model_kinds, agreement() and the gate."""

import json
import random
import re
from collections import Counter
from types import SimpleNamespace

import pytest

from piily.synth import date_shapes, taxonomy, train_sheets, write
from piily.synth import wide_annotate as w
from piily.synth.wide_types import LABEL_SPACE, SheetPerson, SheetValue, WideSheet, write_sheets
from piily.synth.write import Rejected
from piily.types import Doc, Span, write_jsonl


def strings(text: str, spans: list[Span]) -> list[tuple[str, str]]:
    return [(span.label, text[span.start:span.end]) for span in spans]


def span_of(text: str, value: str, label: str) -> Span:
    start = text.index(value)
    return Span(start, start + len(value), label)


# ---- the prompt comes from the taxonomy -------------------------------------------------------------

V1_ANNOTATED = ("AGE", "GENDER", "NATIONALITY", "MARITAL_STATUS", "OCCUPATION", "EDUCATION", "INCOME", "PHYSICAL_DESCRIPTION", "ETHNICITY", "RELIGION",
                "POLITICAL_OR_UNION", "SEXUAL_ORIENTATION", "HEALTH", "CRIMINAL_RECORD", "ORGANIZATION", "LOCATION", "DATE", "AMOUNT")


def test_the_model_finds_the_18_families_and_the_pass_gives_the_27_annotated_classes():
    """Decision D37: the names of the find steps are the 18 annotated classes of label space v1, so the split of v2 changes no enum."""
    assert len(w.FIND_CLASSES) == 18 and set(w.FIND_CLASSES) == set(V1_ANNOTATED)
    assert w.FIND_CLASSES == V1_ANNOTATED  # fix round: HEALTH stood last, after AMOUNT, because the v2 table has the new health classes at its end
    assert len(w.ANNOTATED) == 27 and all(taxonomy.CLASS[name].completion == "annotated" for name in w.ANNOTATED)
    assert w.SPAN_ENTRY["properties"]["class"]["enum"] == list(w.FIND_CLASSES) and set(w.CANDIDATE_CLASSES) <= set(w.FIND_CLASSES)
    assert sorted(name for members in w.MEMBERS.values() for name in members) == sorted(w.ANNOTATED)  # every annotated class is in exactly one family
    assert list(w.MEMBERS) == list(w.FIND_CLASSES) and all(taxonomy.family(name) == family for family, members in w.MEMBERS.items() for name in members)
    groups = {family: members for family, members in w.MEMBERS.items() if members != (family,)}
    assert groups == {
        "HEALTH": ("HEALTH_CONDITION", "MEDICATION", "MEDICAL_PROCEDURE", "MEDICAL_TEST_RESULT", "GENETIC_DATA", "MENTAL_HEALTH", "SUBSTANCE_USE"),
        "LOCATION": ("LOCATION", "REGION_OR_COUNTRY", "PLACE_OF_BIRTH"), "DATE": ("DATE", "TIMESTAMP"),
    }
    assert "MEDICAL_CODE" not in w.ANNOTATED and w.FAMILY["MEDICAL_CODE"] == "HEALTH"  # a closed class of the family: the sheet gives it, the model does not


def test_a_family_is_sensitive_when_its_classes_are():
    """quote_places and without_overlaps asked taxonomy.CLASS for the tier of a label; HEALTH is no class of label space v2."""
    assert w.SENSITIVE_FAMILIES == set(V1_ANNOTATED) - {"ORGANIZATION", "LOCATION", "DATE", "AMOUNT"}
    assert taxonomy.CLASS["PLACE_OF_BIRTH"].tier == "direct"  # the one class of a context family that is not context
    text = "asthma in Graz"
    assert w.without_overlaps([span_of(text, "asthma in Graz", "LOCATION"), span_of(text, "asthma", "HEALTH")], []) == [span_of(text, "asthma", "HEALTH")]


def test_the_prompt_holds_definition_boundary_and_examples_of_every_annotated_class():
    for name in w.ANNOTATED:
        boundary = taxonomy.CLASS[name].boundary.removesuffix(w.SHARED_BOUNDARY.get(w.FAMILY[name], "")).rstrip()  # the shared text stands in the head line
        assert f"{name}. {taxonomy.CLASS[name].definition} {boundary}\n" in w.SYSTEM
    for entity_type in taxonomy.ENTITY_TYPES:
        if entity_type.label_class in w.ANNOTATED:
            assert f"  - {entity_type.name}: " in w.SYSTEM
    assert "PERSON_NAME. " not in w.SYSTEM and "MEDICAL_CODE. " not in w.SYSTEM  # a closed class is not described


def test_the_prompt_shows_a_family_of_several_classes_as_a_group_with_its_name():
    assert w.class_text("AGE").startswith(f"AGE. {taxonomy.CLASS['AGE'].definition}") and "A group of" not in w.class_text("AGE")
    health = w.class_text("HEALTH").splitlines()
    assert health[0] == ("HEALTH. A group of 7 classes: HEALTH_CONDITION, MEDICATION, MEDICAL_PROCEDURE, MEDICAL_TEST_RESULT, GENETIC_DATA, MENTAL_HEALTH, "
                         f"SUBSTANCE_USE. A span of each of them has the name HEALTH. {taxonomy.HEALTH_COMMON}")
    assert w.class_text("DATE").splitlines()[0] == "DATE. A group of 2 classes: DATE, TIMESTAMP. A span of each of them has the name DATE."
    assert health[1].startswith(f"  HEALTH_CONDITION. {taxonomy.CLASS['HEALTH_CONDITION'].definition}")
    assert health[2] == f"    - {taxonomy.entity_types_of('HEALTH_CONDITION')[0].name}: " + health[2].split(": ", 1)[1]
    for family in ("HEALTH", "LOCATION", "DATE"):
        assert w.class_text(family) in w.SYSTEM
    assert "HEALTH, LOCATION, DATE are groups of classes. In the marks of the document and in every answer, a span of a class of a group has the name of the group" in w.SYSTEM
    sensitive, context = w.SYSTEM.index("Sensitive classes (an attribute of one person):"), w.SYSTEM.index("Context classes (not personal alone")
    assert sensitive < w.SYSTEM.index("\nHEALTH. A group of 7 classes") < context < w.SYSTEM.index("\nLOCATION. A group of 3 classes") < w.SYSTEM.index("\nRULES\n")


def test_the_prompt_prints_the_families_in_the_order_of_label_space_v1():
    """Decision D37, step 4: the find prompt differs from the v1 prompt by the class texts only, so each family stands where its v1 class stood."""
    starts = [w.SYSTEM.index(f"\n{family}. ") for family in V1_ANNOTATED]
    assert starts == sorted(starts)
    assert w.SYSTEM.index("\nSEXUAL_ORIENTATION. ") < w.SYSTEM.index("\nHEALTH. A group of") < w.SYSTEM.index("\nCRIMINAL_RECORD. ")


def test_the_prompt_says_that_a_class_of_another_tier_stands_in_the_context_list_with_its_group():
    """PLACE_OF_BIRTH is of the tier direct and was printed under 'Context classes (not personal alone)' without a word."""
    not_context = [name for family in w.FIND_CLASSES if family not in w.SENSITIVE_FAMILIES for name in w.MEMBERS[family] if taxonomy.CLASS[name].tier != "context"]
    assert not_context == ["PLACE_OF_BIRTH"]
    assert "\nContext classes (not personal alone; PLACE_OF_BIRTH is personal data and stands here with its group LOCATION):\nORGANIZATION. " in w.SYSTEM


def test_the_prompt_holds_the_rule_paragraphs_of_the_module_text():
    sensitive = w.paragraph("Sensitive classes.")
    assert sensitive.startswith("Sensitive classes. (1) Tied to a person") and "it is ORGANIZATION). (6) Membership:" in sensitive
    assert sensitive.endswith("(7) Health facts: a bare yes or no is never a span; the span is the condition, the substance or the status word (Diabetes: yes). "
                              "A health field whose value is only a word like none is one span as in (2) (Medication: none).")
    assert "\n" not in sensitive and sensitive in w.SYSTEM
    assert w.paragraph("Left out on purpose").endswith('("retinal scan on file").')
    assert w.paragraph("Left out on purpose") in w.SYSTEM


def test_a_missing_paragraph_of_the_module_text_is_an_error():
    with pytest.raises(ValueError, match="no paragraph"):
        w.paragraph("A paragraph that the taxonomy does not have")


def test_the_prompt_holds_every_sharpened_rule_and_the_review_step():
    for rule in w.SHARPENED_RULES:
        assert f"- {rule}\n" in w.SYSTEM
    rules, first, review = w.SYSTEM.index("\nRULES\n"), w.SYSTEM.index("\nDOCUMENT AND ANSWER (first step)\n"), w.SYSTEM.index("\nREVIEW (second step")
    assert rules < w.SYSTEM.index(w.SHARPENED_RULES[0]) < first < review  # one prompt for both steps: the rules stand before the two answer forms
    assert f'the message starts with "{w.REVIEW_HEAD}"' in w.SYSTEM
    assert "⟦NONE|value⟧ is a string that code knows has no label" in w.SYSTEM and "⟦7:CLASS|value⟧" in w.SYSTEM


@pytest.mark.parametrize("phrase", [
    "No person, no label.",  # 'aucun frais lié au diabète' got HEALTH
    "is never a span alone",  # 'Eintragungen: keine' got CRIMINAL_RECORD on 'keine'
    "Kein Nachweis einer [Teilleistungsstörung]",  # a denied finding was missed
    "ORGANIZATION needs a proper name",  # 'Security Operations Center' got ORGANIZATION
    "A verb (works, travaille, arbeitet, trabaja, lavora, trabalha) is never in it.",  # a verb stood inside an OCCUPATION span
    "is LOCATION, also when it is named once and in passing",  # 'Barcelona' and 'Brasil' were missed
    "[MUNICIPALIDAD DE ROSARIO] above the title of a form",  # an authority in the first line was missed
    "has no label, also when it holds the name of its maker",  # 'Microsoft 365' got ORGANIZATION
    "aged [85]",  # the cue word stood inside an AGE span
    "A line where no box is ticked states nothing.",  # 'Cittadinanza italiana: [X] sì' was missed
    # the pilot (results/logs/wide_fix/verify_annotated):
    "il nipotino è [allergico]",  # a health fact said in passing in a family chat was missed
    "BOLETÍN COMUNITARIO – [MARZO DE 2026]",  # a month with its year in a title was missed in one of two runs
    "\"DEMANDE DE BOURSE D'ÉTUDES – ÉCOLE PRIMAIRE\"",  # a school level in a form title got EDUCATION
    "[coordinadora] de una academia de idiomas pequeña",  # the kind of employer stood inside an OCCUPATION span
    "Date established: [12 March 2011]",  # the founding date of a firm had no label
    "[Diabetes]: [ ] Sim [x] Não",  # a ticked 'no' had no label
    "Montant: [0,0042 BTC]",  # an amount in a crypto currency had no label
    "the campaign manager ([89])",  # an age in brackets
    "Plantonista: [engenheira] de [40 anos]",  # a job noun with an age as the value of a field had no OCCUPATION
    "pt. [donna] [58 y/o]",  # the sex word of the clinical shorthand had no GENDER
    "3. DIRECCIÓN EN [COLOMBIA]",  # a country in the name of a field had no label
    "Sindicato: [CCOO] on a membership form",  # decision D4: the union of a member is POLITICAL_OR_UNION
    # the first fresh sample of round 2 (results/logs/wide_fix2/annotator/fresh1.json):
    "a second user ([woman], [52])",  # the sex word of the shorthand in brackets had no GENDER
    "bonus approx. [£400] pa",  # the yearly bonus of an employee got AMOUNT, not INCOME
    "Tipo contratto = [Tempo determinato]",  # the kind of contract of an employee had no OCCUPATION
    "Justiça Eleitoral",  # a national authority with general words lost its label
    "portare i referti",  # a word for medical papers got HEALTH
    # the second pilot (results/logs/wide_fix2/verify_annotated/a/judgements.json):
    "Owner: Garnet Singh, [system administrator]",  # wide_pilot2-en-000141: a job after a name and a comma had no OCCUPATION
    "A full date that stands alone in its line",  # wide_pilot2-en-000075: the date line of a press release had no DATE in 3 of 3 runs
    "\"My knees aren't what they were\"",  # wide_pilot2-en-000188: a hint and a service on a booking got HEALTH
    "staffing shortages at [Shepparton hospital]",  # wide_pilot2-en-000053: LOCATION on the town inside the name of a body
    # the third pilot (results/logs/wide_fix3/verify_annotated/a/judgements.json):
    "sans [effet indésirable] signalé",  # wide_pilot3-fr-000099: a denied finding in French was missed in 3 of 3 runs
    "sin [efectos adversos] referidos",  # wide_pilot3-es-000014: the same in Spanish
    "sem [hematúria] significativa",  # wide_pilot3-pt-000048: the same in Portuguese
    "Ultrassonografia: [rins de dimensões reduzidas bilateralmente]",  # wide_pilot3-pt-000048: the finding in the line of an examination was missed
    "[Frecuencia cardíaca: 68 latidos por minuto]",  # wide_pilot3-es-000014: a vital value beside a labelled one was missed (fix round of wave 2: with its name)
    "\"Chat OLX · exportado a 27/10/2025\"",  # wide_pilot3-pt-000037: the platform in the title of a chat export got ORGANIZATION
    "Ministério Público; Ministerio Fiscal",  # wide_pilot3-pt-000084: a national authority with general words had no label
    "Child: [boy], aged [3]",  # wide_pilot3-en-000056: decision D30, a sex noun as the value of a field had no GENDER in 3 of 3 runs
])
def test_the_prompt_holds_the_rule_for_each_error_that_the_readers_found(phrase):
    assert phrase in " ".join(w.SHARPENED_RULES)


@pytest.mark.parametrize("body", [
    "CITY PUBLIC SAFETY OFFICE", "JUZGADO DE PRIMERA INSTANCIA E INSTRUCCIÓN", "KANTONSPOLIZEI – POLIZEIPOSTEN", "Klinik am Stadtspital",
    "Istituto di Scienze Sociali, Univ.", "Biobanca del Centro di studio clinico",
])
def test_a_body_named_by_general_words_in_the_first_line_is_a_no_label_case(body):
    """6 of the 11 pilot documents with an error: the letterhead rule went before 'ORGANIZATION needs a proper name'."""
    rule = next(rule for rule in w.SHARPENED_RULES if rule.startswith("ORGANIZATION needs a proper name"))
    assert body in rule.split("No label: ")[1]
    assert "The first line is no exception to the ORGANIZATION rule: a sender that it names with general words only has no label." in w.SYSTEM
    assert "sends or issues the document is an ORGANIZATION span at each place" not in w.SYSTEM  # the old letterhead rule had no condition


def test_the_taxonomy_states_the_proper_name_rule_once_for_the_prompt_and_the_readers():
    boundary = taxonomy.CLASS["ORGANIZATION"].boundary
    assert "A unit named only by its function (Security Operations Center, IT-Helpdesk" in boundary and "have no label, also in capitals in a letterhead" in boundary
    assert "one ORGANIZATION span with the place inside and no LOCATION span on the place (Municipalidad de Rosario" in boundary
    assert boundary in w.SYSTEM


def test_no_lookalike_of_a_place_type_speaks_against_the_location_definition():
    """'town in news context', 'general geography' and 'town as plain context' said 'No label' for places that the definition labels."""
    assert "Every place that the text names as a place is labelled" in taxonomy.CLASS["LOCATION"].definition
    for phrase in ("town in news context", "general geography", "town as plain context", "This rule goes before the look-alikes"):
        assert phrase not in w.SYSTEM
    for entity_type in (entity_type for name in w.MEMBERS["LOCATION"] for entity_type in taxonomy.entity_types_of(name)):
        assert not any("context" in lookalike or "geography" in lookalike for lookalike in entity_type.lookalikes), entity_type.id


def test_the_prompt_shows_an_example_with_its_cue():
    """The example was cut at its last ': ', so 'dependants: [2]' stood as '[2]' and 'casier judiciaire : [néant]' as '[néant]'. Batch 5 (item
    M5): the example of the taxonomy is '[casier judiciaire] : néant' now, the term alone; the prompt still shows it whole."""
    assert "Sex: [F]; " in w.SYSTEM and "dependants: [2]; " in w.SYSTEM
    assert "; [casier judiciaire] : néant; " in w.SYSTEM and "; [néant]; " not in w.SYSTEM and "; néant; " not in w.SYSTEM


def test_a_field_that_denies_a_record_has_one_rule_in_the_taxonomy_and_in_the_prompt():
    """Batch 5 (item M5, lead decision D3): a field of the criminal record is no longer one span from the field name to the empty word. The
    span is the term alone, in rule (2) of the sensitive classes, in the example of the entity type and in the rule on denied facts."""
    sensitive = w.paragraph("Sensitive classes.")
    assert "the status phrase runs from the term in the field name to that word, as one span (Allergies: none)" in sensitive
    assert ("A criminal record is the exception, stated or denied: the span is the record or offence term alone, and the negation, the verb and the empty "
            "word stay outside (no convictions: the span is convictions; casier judiciaire : néant: the span is casier judiciaire; Vorstrafen: keine: the span "
            "is Vorstrafen).") in sensitive
    assert "the span is the term, and the \"no\" and the boxes stay outside (Diabetes: [ ] yes [x] no)" in sensitive
    assert taxonomy.spans_of("fr: [casier judiciaire] : néant") == ("casier judiciaire",)
    assert "fr: [casier judiciaire] : néant" in taxonomy.ENTITY["conviction_or_sentence"].formats
    denied = rule("A fact that the text denies or excludes for a person.")
    assert "[casier judiciaire] : néant" in denied and "[Vorstrafen]: keine" in denied and "[casier judiciaire : néant]" not in w.SYSTEM


@pytest.mark.parametrize("language_case", [
    "aucun frais lié au diabète", "Antrag auf Bürgergeld", "folleto sobre la diabetes", "alert on the word 'cancer'", "corso sulla celiachia",
    "campanha de vacinação contra a gripe",
])
def test_the_no_person_rule_has_a_case_in_each_of_the_six_languages(language_case):
    assert language_case in w.SHARPENED_RULES[0]


@pytest.mark.parametrize("labelled, unlabelled", [
    ("Child: [boy], aged [3]", "the boy ran home"),
    ("Kind: [Junge], [3 Jahre]", "der Junge lief nach Hause"),
    ("Enfant : [fille], [4 ans]", "la fille est rentrée seule"),
    ("Paciente: [varón] de [78 años]", "comparece el denunciante, varón de [47 años], quien declara"),
    ("Vittima: la denunciante, [donna] di [37 anni]", "il protagonista è un uomo di [42 anni]"),
    ("Descrição: [homem], cerca de [44 anos]", "encaminho o Sr. Nogueira, homem de [72 anos], acompanhado na nossa unidade"),
])
def test_a_sex_noun_is_gender_as_a_field_value_and_not_in_a_running_sentence_in_the_six_languages(labelled, unlabelled):
    """Decision D30. wide_pilot3-en-000056 'Child: boy, aged 3' had no GENDER span in 3 of 3 runs: the class text named only the sex field."""
    rule = next(rule for rule in w.SHARPENED_RULES if rule.startswith("GENDER."))
    two_places, sentence = rule.split("In a running sentence, which has a verb, the same noun has no label")
    assert labelled in two_places and unlabelled in sentence
    gender = taxonomy.CLASS["GENDER"]
    assert "as a noun that states the sex of the person as the value of a field or in a list of attributes (Child: boy, aged 3; Kind: Junge, 3 Jahre" in gender.definition
    assert "Not a person noun in a running sentence, also with an age (the boy ran home" in gender.boundary


# ---- the rules of round 5 (label space v2; results/logs/v2_build/spec.md, package annotator-rules) -------------------

def rule(start: str) -> str:
    """The one sharpened rule that starts with these words."""
    found = [text for text in w.SHARPENED_RULES if text.startswith(start)]
    assert len(found) == 1, start
    return found[0]


# The five cases of the hand check of wide_pilot4 (round 4, verify.annotated) and the two lead lines (question Q6), with the document that showed
# each: rule start -> cases, in the order en, fr, es, de, it, pt where a rule has all six.
ROUND_4_CASES = {
    "DATE.": ["pay period: [March 2025]", "période de paie : [avril 2025]", "Periodo facturado: [junio de 2025]", "Abrechnungsmonat [Mai 2025]",  # es-000036
              "busta paga di [marzo 2025]", "recibo de vencimento de [maio de 2025]"],
    "CRIMINAL_RECORD is more than a conviction.": [
        "a [fine of 30 day-fines]", "une [amende de 40 jours-amende]", "la [multa de 60 días] con cuota diaria de 6 euros",
        "eine [Geldstrafe von 30 Tagessätzen] zu je 25 Euro", "la [multa di 30 aliquote giornaliere]", "multa de [40 dias]"],  # it-000032; pt as the verifier wrote it
    "GENDER.": ["[male] pt, [61 y/o]", "patiente [féminine], [61 ans]", "pt. [femenina] [30 a]", "Patient [männlich], [54 J.]", "paziente [maschio] di [45 anni]",
                "Paciente [masculino] de [39 anos]"],  # pt-000039
    "HEALTH: where a span ends": [
        "walks with a [walking frame]", "se déplace avec un [déambulateur]", "camina con [andador]", "geht am [Rollator]", "cammina con il [deambulatore]",  # en-000030
        "desloca-se com [andarilho]",
        "general condition [poor]", "état général [altéré]", "estado general [regular]", "[AZ mäßig]", "condizioni generali [scadute]", "estado geral [debilitado]"],  # de-000002
    "ETHNICITY.": ["Interpreter: [Kriol] to English", "Langue de l'interprétation : [russe]", "intérprete de [árabe] presente", "Dolmetscher für [Tigrinya] bestellt",  # en-000035
                   "interprete di [bengalese]", "intérprete de [crioulo]"],
    "AGE.": ["at the age of [nineteen]", "à l'âge de [dix-sept ans]", "a los [veinte años] emigró", "mit [16 Jahren] ausgewandert", "all'età di [diciannove anni]",  # it-000025
             "até os [quinze anos]"],  # pt-000012
}


@pytest.mark.parametrize("start, case", [(start, case) for start, cases in ROUND_4_CASES.items() for case in cases])
def test_the_prompt_holds_the_cases_of_round_4_in_the_six_languages(start, case):
    assert case in rule(start) and f"- {rule(start)}\n" in w.SYSTEM


def test_a_fiscal_period_has_no_label_and_the_amount_per_day_of_a_sentence_stays_an_amount():
    assert "A fiscal period has no label (Q3 2025; exercice 2024; ejercicio 2024; Geschäftsjahr 2024/25; esercizio 2024; exercício de 2024)." in rule("DATE.")
    assert "A sentence in day units is one span, and the amount per day stays an AMOUNT" in rule("CRIMINAL_RECORD is more than a conviction.")
    assert "the language into which the interpreter speaks has none" in rule("ETHNICITY.")
    assert ("A general state that is good has no span (general condition good; bon état général; buen estado general; AZ gut; buone condizioni generali; "
            "bom estado geral)") in rule("HEALTH: where a span ends")
    assert "The German shorthand AZ is one span with its grade" in rule("HEALTH: where a span ends")  # why [AZ mäßig] differs from the five other cases


# A code of a coding system that has no mark, as the rule shows it -> the line of a document with that code (fix round of wave 2).
UNMARKED_CODES = [
    ("ICD-10 [F32.1]", "ICD-10 F32.1"), ("CIM-10 : [J45.0]", "CIM-10 : J45.0"), ("Código CIE-10 adicional: [E66.9]", "Código CIE-10 adicional: E66.9"),
    ("OPS [5-511.11]", "OPS 5-511.11"), ("ATC: [C09AA05]", "ATC: C09AA05"), ("CID-10 [I10]", "CID-10 I10"),
]

# The rule texts of label space v2 (task 3 of the package): rule start -> the rule sentence, then its cases in the order en, fr, es, de, it, pt.
V2_RULES = {
    "HEALTH: more kinds of fact": [
        ("Family history: the span is the disease of the relative, and the relation noun stays outside",
         ["mother had [breast cancer]", "antécédents familiaux : [diabète] (mère)", "madre con [hipertensión]", "Vater: [Herzinfarkt] mit 54", "padre deceduto per [ictus]",
          "avó materna com [Alzheimer]"]),
        ("A sick-leave word is a span where it says that the person cannot work for a health reason",
         ["on [sick leave] since March", "en [arrêt maladie]", "de [baja médica]", "seit Montag [krankgeschrieben]", "in [malattia] dal 3 marzo", "de [baixa médica]"]),
        ("Maternity leave is a HEALTH span",
         ["[maternity leave]", "[congé maternité]", "[baja por maternidad]", "[Mutterschutz]", "[congedo di maternità]", "[licença de maternidade]"]),
        ("parental leave is OCCUPATION", ["[parental leave]", "[congé parental]", "[permiso parental]", "[Elternzeit]", "[congedo parentale]", "[licença parental]"]),
        ("The use of tobacco, alcohol or drugs by the person is a span with its status or its amount",
         ["smokes [20 cigarettes a day]", "[tabagisme actif]", "[fumador ocasional]", "[Nikotin 10 Zig/Tag]", "[2 bicchieri di vino al giorno]", "[ex-fumador]",
          "[Alkohol gelegentlich]", "[consumo de cannabis los fines de semana]"]),  # the frequency is inside in both (fix round: one form)
        ("A drink or a cigarette in a story has no span",
         ["we had a beer", "on a bu un verre", "tomamos una caña", "wir tranken ein Bier", "abbiamo bevuto un bicchiere", "bebemos uma cerveja"]),
        ("An administrative health status shows a condition without its name and is a span with its number",
         ["[registered disabled]", "en [ALD]", "[discapacidad del 33 %]", "[GdB 50]", "[invalidità civile al 75%]", "[incapacidade de 60%]"]),
        ("In a field the span runs from the status term to its number", ["[Grad der Behinderung: 50]", "[Discapacidad reconocida: 33 %]"]),
        ("A blood type and a donor or directive status are spans only where a field or a cue word names them",
         ["blood type [AB+]", "groupe sanguin [O négatif]", "grupo sanguíneo: [0+]", "Blutgruppe: [A+]", "gruppo sanguigno [B-]", "tipo sanguíneo [A-]",
          "[organ donor]", "[directives anticipées] rédigées", "[testamento vital] registrado", "[Patientenverfügung] liegt vor", "[DAT] depositate", "[dador de órgãos]"]),
        ("A bare yes or no is never a span: the term of the field is the span",
         ["[Smoking]: no", "[Tabac] : ☐ oui ☒ non", "[Tabaco]: no", "[Raucher]: nein", "[Fumo]: no", "[Álcool]: não"]),
    ],
    "HEALTH: where a span ends": [
        ("A code of a coding system (ICD-10, CIM-10, CIE-10, CID-10, OPS, CCAM, ATC, LOINC, PZN) is never inside the span of the words beside it",
         ["Diagnose: [Diabetes mellitus Typ 2] (⟦MEDICAL_CODE|E11.9⟧)"]),
        ("A code without a mark was not on the sheet: report it as a HEALTH span of its own, the code alone",
         [case for case, _ in UNMARKED_CODES]),
        ("A score with its value is a span", ["[PHQ-9: 17]", "[EVA 7/10]", "[Glasgow 15]", "[Barthel-Index 60]", "[NIHSS 4]", "[BMI 31,4]"]),
        ("Weight and height stay PHYSICAL_DESCRIPTION, also in a clinical text",
         ["weight [74 kg]", "taille [1,68 m]", "peso [68 kg]", "Gewicht [82 kg]", "altezza [1,75 m]", "altura [1,62 m]"]),
        ("A body part alone (the left knee; le genou gauche; la rodilla izquierda; das linke Knie; il ginocchio sinistro; o joelho esquerdo), a qualifier alone "
         "(severe; chronic; sévère; leve; chronisch; grave) and an event word alone (admitted; hospitalisé; ingresado; entlassen; ricoverato; internado) have no "
         "span; the stage and the body site stay inside the span of the finding",
         ["[stage III colon cancer]", "[fracture du poignet gauche]", "[fractura de cadera izquierda]", "[Gonarthrose rechts]", "[carcinoma mammario stadio II]",
          "[fratura do punho esquerdo]"]),
        ("A word of degree that stands right before or right after the finding in its phrase stays inside the span too",
         ["[mild left ventricular hypertrophy]", "[migraines sévères]", "[hipopotasemia leve]", "[leichte altersbedingte Atrophie]", "[lieve anemia normocitica]",
          "[dor lombar intensa]"]),
        ("After a denied finding, a word like significant, relevant or known belongs to the denial and stays outside", ["sem [hematúria] significativa"]),
        ("A drug in an order, on a receipt or in a claim of one person is a span, and the other products on it are not",
         ["1 x [Ibuprofen 400 mg] on a pharmacy receipt", "remboursement : [Doliprane 1000 mg]", "pedido de [Enantyum 25 mg]", "Erstattung für [Marcumar]",
          "ricetta: [Tachipirina 1000]", "reembolso de [Ben-u-ron 1 g]"]),
    ],
    "CRIMINAL_RECORD is more than a conviction.": [
        ("A sanction or a proceeding of an authority against the person, a supervision measure, a hit on a watch list and a traffic offence with points or a ban are spans",
         ["[deportation order]", "[bracelet électronique]", "[orden de alejamiento]", "[Entzug der Fahrerlaubnis]", "[obbligo di firma]", "[pulseira eletrónica]",
          "[driving ban of 6 months]", "[retrait de 4 points]", "[retirada de 4 puntos]", "[3 Punkte in Flensburg]", "[sospensione della patente per 3 mesi]",
          "[inibição de conduzir por 3 meses]"]),
        ("A hit on a watch list is the hit word",
         ["watch-list screening: [hit]", "criblage sanctions : [correspondance positive]", "listas de sanciones: [coincidencia]", "Sanktionslistenprüfung: [Treffer]",
          "liste sanzioni: [riscontro positivo]", "listas de sanções: [correspondência positiva]"]),
        ("Points and a ban in a field are one span from the term to its value",
         ["[Punkte in Flensburg: 5]", "[Points retirés : 4]", "[Fahrerlaubnis: für 9 Monate entzogen]", "[Permis de conduire : suspendu 6 mois]"]),
        ("The stated status of a person as the victim of an offence against the person, or as a protected witness, is a span: the status words with the offence",
         ["[victim of domestic violence]", "[victime de violences conjugales]", "[víctima de violencia de género]", "[Opfer häuslicher Gewalt]", "[vittima di stalking]",
          "[vítima de violência doméstica]", "[protected witness]", "[témoin protégé]", "[testigo protegido]", "im [Zeugenschutzprogramm]", "[testimone di giustizia]",
          "[testemunha protegida]"]),
        ("No label: a fine as an amount alone, which is an AMOUNT", ["fine: £60", "amende : 135 €", "multa: 200 €", "Bußgeld: 35 Euro", "sanzione: 173 euro", "coima: 120 €"]),
        ("a parking fine",
         ["parking ticket", "amende de stationnement", "multa de aparcamiento", "Strafzettel", "multa per divieto di sosta", "multa de estacionamento"]),
        ("a bare \"no hit\" of a screening", ["no hit", "aucune correspondance", "sin coincidencias", "kein Treffer", "nessun riscontro", "sem ocorrências"]),
        ("the flag of a politically exposed person", ["PEP: yes", "PPE : oui", "PEP: sí", "PEP: ja", "PEP: sì", "PEP: sim"]),
        ("a property offence that the person reports or suffered",
         ["reported the theft of her bike", "victime d'une escroquerie", "denunció el robo de su coche", "Anzeige wegen Diebstahls erstattet", "ha denunciato il furto",
          "apresentou queixa por burla"]),
        ("A sanction by the employer is OCCUPATION, also when the employer is an authority",
         ["[written warning]", "[avertissement]", "[suspensión de empleo y sueldo]", "[Abmahnung]", "[sospensione disciplinare]", "[suspensão disciplinar]"]),
    ],
    "First person.": [
        ("\"I\" and \"my\" name a specific person in every sensitive class: a fact that a writer states about himself in a prompt, a chat or a mail gets its span like a "
         "fact about a third person",
         ["I have [asthma] and I'm [unemployed]", "je suis [diabétique]", "soy [católica]", "ich bin [geschieden]", "sono [disoccupato]", "sou [bissexual]"]),
    ],
    "Membership.": [
        ("the body is the span, with the class of the category",
         ["member of the [parish of St. Martin] (RELIGION)", "membre du [Centre LGBTI de Lyon] (SEXUAL_ORIENTATION)", "va a [Alcohólicos Anónimos] cada martes (HEALTH)",
          "Mitglied der [Diabetes-Selbsthilfegruppe Kassel] (HEALTH)", "iscritto all'[Arcigay] (SEXUAL_ORIENTATION)", "membro da [Igreja Universal do Reino de Deus] (RELIGION)"]),
        ("A works council seat and the membership of a professional association have no label of a sensitive class",
         ["member of the bar association", "élue au CSE", "miembro del comité de empresa", "Betriebsratsmitglied", "iscritto all'Ordine degli Ingegneri",
          "membro da Ordem dos Médicos"]),
        ("A religious practice is a span only as an explicit statement about one person, and the span is the word of the practice",
         ["I go to [Mass] every Sunday", "il fait le [ramadan]", "guarda el [sabbat]", "sie geht jeden Freitag zum [Freitagsgebet]", "va a [messa] ogni domenica",
          "frequenta o [culto] todos os domingos"]),
        ("A meal order or a menu has no span",
         ["a kosher meal on a booking", "menu halal", "menú sin cerdo", "vegetarisches Menü", "pasto kosher", "refeição halal"]),
    ],
    "More kinds of status.": [
        ("Custody, adoption and foster care are MARITAL_STATUS",
         ["[sole custody]", "[garde alternée]", "[adoptada]", "[alleiniges Sorgerecht]", "in [affido familiare]", "em [acolhimento familiar]"]),
        ("A leave or an absence in the work record of a person is OCCUPATION (sick leave and maternity leave are HEALTH)",
         ["[unpaid leave]", "[congé sans solde]", "[excedencia voluntaria]", "[unbezahlter Urlaub]", "[aspettativa non retribuita]", "[licença sem vencimento]"]),
        ("The enrolment status, the field of study and the attendance record of a person are EDUCATION",
         ["[enrolled full-time]", "étudiante en [droit]", "estudia [Ingeniería Informática]", "[exmatrikuliert]", "[fuori corso]", "[3 faltas injustificadas]"]),
        ("A maintenance payment and a garnishment of the wages of one person are INCOME, not AMOUNT: decide the candidate as INCOME",
         ["of [£350] a month", "de [300 €]", "[250,00 €]", "[412,50 €] monatlich", "[180 euro] al mese", "de [150 €]"]),
    ],
    "DATE.": [
        ("The year does not decide: a date with a year long ago is a DATE unless a birth cue stands in its sentence, field or column header",
         ["purchased on [14 March 1987]", "acte notarié du [12 mai 1969]", "escritura de [4 de abril de 1991]", "Heirat am [3. Juni 1978]", "immatricolata il [9 settembre 1994]",
          "contrato de arrendamento de [2 de fevereiro de 1983]"]),
    ],
}


@pytest.mark.parametrize("start, sentence, cases", [(start, sentence, cases) for start, parts in V2_RULES.items() for sentence, cases in parts])
def test_the_prompt_holds_each_rule_of_label_space_v2_with_its_cases(start, sentence, cases):
    text = rule(start)
    assert sentence in text and f"- {text}\n" in w.SYSTEM
    place = text.index(sentence)
    for case in cases:
        assert case in text[place:], case  # the cases stand after their rule sentence


def test_a_drug_and_its_dose_written_together_are_one_span():
    """Decision D44.4. The hand check of round 4 found one span in wide_pilot4-es-000020 and two in es-000033: the taxonomy said one span, the rule
    showed the dose alone."""
    health = rule("HEALTH in a text about one patient.")
    together = "A drug and its dose written together are one span"
    for case in ("[metformin 850 mg twice daily]", "[amoxicilline 1 g trois fois par jour]", "[Ibuprofeno 400 mg cada 8 horas]", "[Ramipril 5 mg 1-0-0]",
                 "[atorvastatina 20 mg alla sera]", "[sinvastatina 20 mg à noite]"):
        assert case in health[health.index(together):]
    assert "a dose that stands apart from its drug, in another cell or after other words, is a span of its own: Posologie : [une gélule matin et soir]; [1-0-1]" in health
    assert "drug and dose are one span when written together" in taxonomy.ENTITY["medication_dose"].notes  # the taxonomy says the same


def test_the_use_of_a_substance_is_no_longer_a_no_span_case_of_the_recall_step():
    """Label space v2 has the class SUBSTANCE_USE. The recall prompt of round 4 told the model to report no span for 'a habit of the person where
    the text names no disorder (drinks alcohol at weekends; fumador ocasional)'."""
    recall = w.SYSTEM[w.SYSTEM.index("HEALTH RECALL (third step"):]
    assert "a habit of the person" not in w.SYSTEM and "drinks alcohol at weekends" not in w.SYSTEM
    assert "fumador ocasional" not in recall.split("Report no span for:")[1]
    assert "[fumador ocasional]" in recall and "[fumador ocasional]" in rule("HEALTH: more kinds of fact")  # now a span case
    assert "a drink or a cigarette in a story (we had a beer)" in recall.split("Report no span for:")[1]


def test_the_recall_step_names_the_two_kinds_that_round_4_and_label_space_v2_add():
    """wide_pilot4-es-000048: 'deterioro funcional laboral parcial' after the diagnosis was missed in 3 of 3 runs."""
    assert w.HEALTH_KINDS[-3:-1] == ("a loss of function or an impairment that a diagnosis sentence lists after the diagnosis", "a use of tobacco, alcohol or drugs")
    assert w.RECALL_ENTRY["properties"]["kind"]["enum"] == list(w.HEALTH_KINDS) and len(w.HEALTH_KINDS) == 10
    assert "padece [agorafobia], con [evitación marcada de lugares concurridos] y [deterioro funcional laboral parcial]" in w.SYSTEM
    for kind in w.HEALTH_KINDS:
        assert kind in w.SYSTEM


def test_the_recall_step_has_a_kind_for_a_health_status_without_a_diagnosis():
    """Fix round of wave 2. The rules make a sick or maternity leave, an official degree, a donor or directive status and a self-help group HEALTH
    spans, but the 9 kinds of the recall step named none of them, and its text says that a word of no kind is no HEALTH span."""
    status = "a health status without a diagnosis (a sick or maternity leave, an official degree or status, a donor or directive status, a self-help group)"
    assert w.HEALTH_KINDS[-1] == status and f"{status}. A word that is none of these kinds is no HEALTH span" in w.SYSTEM


def test_a_code_without_a_mark_is_a_span_of_its_own_so_that_the_document_is_rejected():
    """Fix round of wave 2 (reviewer "annotator"). The rule of wave 2 said 'a code without a mark gets no span': the code that a writer invents
    then has no span, wide_write.generate has nothing to reject (decision D33.3), and package writer checks such codes only in wave 3."""
    health = rule("HEALTH: where a span ends")
    assert "a code without a mark gets no span" not in w.SYSTEM and "is no span of yours" not in w.SYSTEM
    assert "report it as a HEALTH span of its own, the code alone" in health and "code gives it the class of a code" in health
    recall = w.SYSTEM[w.SYSTEM.index("HEALTH RECALL (third step"):]
    assert "a code of a coding system" not in recall.split("Report no span for:")[1]  # the recall step must not undo the rule


def test_a_vital_value_is_one_span_with_the_name_of_what_was_measured():
    """Fix round of wave 2. The class text of MEDICAL_TEST_RESULT says 'One span over the name of the test, the value and the unit'; the rule and
    the recall text showed 'Frecuencia cardíaca: [68 latidos por minuto]'. The model followed the class text in 2 of 2 runs of the reviewer."""
    assert "One span over the name of the test, the value and the unit when they stand together" in taxonomy.CLASS["MEDICAL_TEST_RESULT"].definition
    assert "Frecuencia cardíaca: [68 latidos por minuto]" not in w.SYSTEM
    assert w.SYSTEM.count("[Frecuencia cardíaca: 68 latidos por minuto]") == 2  # in the rule and in the recall text
    assert "a vital value is one span with the name of what was measured and its unit" in rule("HEALTH in a text about one patient.")
    for case in ("[Frecuencia cardíaca: 68 latidos por minuto]", "[Puls 96/min]", "[SpO2 91 %]"):
        assert case in rule("HEALTH in a text about one patient.")


def test_the_prompt_holds_the_rule_for_the_amounts_of_a_bank_message():
    """Decision D40 B3 and lead decision B6 at gate G2: every amount of a bank message is AMOUNT, a balance too; the span is the currency code
    with the number where they are glued, and the bare number in ':61:'. The rule of wave 2 gave a number without a currency code no label, and
    the class text of INCOME gave an account balance to INCOME."""
    bank = rule("Bank message (SWIFT MT103 and MT940, BAI2, ISO 20022).")
    assert f"- {bank}\n" in w.SYSTEM
    assert "Every amount of a bank message is an AMOUNT, also the opening and the closing balance of a statement, never an INCOME: decide its candidate as AMOUNT" in bank
    assert "The amount of a tag is one span with its currency code where the two are glued; the date and the debit or credit mark before it stay outside" in bank
    for case in (":32A:260317[EUR1234,56]", ":33B:[CHF1250,00]", ":71G:[EUR5,00]", ":60F:C260317[EUR1234,56]", ":62F:C260318[EUR984,56]", ":64:C260318[EUR984,56]"):
        assert case in bank
    bare = bank[bank.index("Where the syntax writes the amount without a currency code next to it, the bare number is the span"):]
    for case in (":61:2603180318D[250,00]NTRFNONREF", "16,165,[1500000],V,260318,,REF/", "03,0975312468,USD,010,[500000],,,/", '<InstdAmt Ccy="EUR">[1250.00]</InstdAmt>'):
        assert case in bare
    no_label = bare[bare.index("A control total, a count and an exchange rate have no label"):]
    for case in (":36:1,0897", "49,2010000,5/", "<CtrlSum>", "<NbOfTxs>", "an amount column without a currency outside a bank message has none"):
        assert case in no_label
    assert "has no label, as the AMOUNT text says: the amount of a statement line" not in w.SYSTEM  # the rule of wave 2
    # the class texts say the same
    income, amount = taxonomy.CLASS["INCOME"], taxonomy.CLASS["AMOUNT"]
    assert "every amount of a bank message (MT103, MT940, BAI2, ISO 20022), the balance of the account too" in income.boundary
    assert "Every amount of a bank message (MT103, MT940, BAI2, ISO 20022) is AMOUNT, also a balance" in amount.definition
    assert "A number without a currency sign, code or word next to it has no label" in amount.boundary
    assert "the one exception is an amount of a bank message that its syntax writes bare (the amount of a ':61:' line)" in amount.boundary


def test_the_review_step_names_the_new_kinds():
    review = w.SYSTEM[w.SYSTEM.index("\nREVIEW (second step"):w.SYSTEM.index("\nHEALTH RECALL (third step")]
    for kind in ("family history", "sick leave", "use of tobacco, alcohol or drugs", "an administrative health status", "leave and absence", "custody, adoption",
                 "enrolment, field of study, attendance", "membership of a body", "a measure, a ban, a hit on a watch list, a victim status", "maintenance and garnishment"):
        assert kind in review, kind


# A string that the taxonomy and a rule show in two ways. Each was read: the place decides, and both texts say so.
SPAN_OF_A_RULE_AND_LOOKALIKE_OF_A_TYPE = {
    "M": "gender_or_sex: a size or a unit 'M'; the rule shows the value of a sex field",
    "woman": "gender_or_sex: the noun in a running sentence; the rule shows it as the value of a field and in a list of attributes",
    "malattia": "sick_leave_or_work_incapacity: a disease in general; the rule shows 'in [malattia] dal 3 marzo'",
    "A+": "blood_type: a grade; the rule shows it after a blood-type cue",
}
SPAN_OF_A_TYPE_AND_PLAIN_WORD_OF_A_RULE = {
    "Europe": "supranational_area; the rule shows the time zone Europe/Paris",
    "2019": "date_partial; the rule shows 'since 2019' after its OCCUPATION case and gives no date rule there",
    "celiachia": "diagnosis_or_condition; the rule shows a course about it, without a person",
    "Diebstahls": "offence_or_charge; the rule shows a theft that the person reports",
    "Bürgergeld": "benefit_received; the rule shows the title of a form",
    "parental leave": "leave_or_absence_record; the rule names the kind in its sentence ('parental leave is OCCUPATION') and shows the span right after it",
    "protected witness": "protected_witness_or_informant_status; the rule names the kind in its sentence ('or as a protected witness, is a span') and shows the span after it",
}


def test_no_case_of_a_rule_speaks_against_an_example_of_the_taxonomy():
    """Fix round of wave 2: the rules and the class texts are one prompt, so their cases are compared. A span case of a rule (in square brackets)
    must not be a look-alike of an entity type, and a span of an entity type must not stand in a rule outside the brackets, but for the strings
    that were read (the two tables above). A new overlap fails here until it is read."""
    annotated = [entity_type for entity_type in taxonomy.ENTITY_TYPES if entity_type.label_class in w.ANNOTATED]
    lookalikes = {piece.strip().casefold() for entity_type in annotated for text in entity_type.lookalikes
                  for piece in [*re.findall(r"'([^']+)'", text), *(part for group in re.findall(r"\(([^)]*)\)", text) for part in re.split(r"[;,] ", group))]}
    spans_of_rules = {case for text in w.SHARPENED_RULES for case in re.findall(r"\[([^\]\[]+)\]", text)}
    assert {case for case in spans_of_rules if case.casefold() in lookalikes} == set(SPAN_OF_A_RULE_AND_LOOKALIKE_OF_A_TYPE)
    spans_of_types = {span for entity_type in annotated for form in entity_type.formats for span in taxonomy.spans_of(form) if len(span) >= 4}
    plain = [re.sub(r"\[[^\]\[]*\]", "[]", text) for text in w.SHARPENED_RULES]  # the rules without their span cases
    outside = {span for span in spans_of_types if any(re.search(rf"(?<![^\W_]){re.escape(span)}(?![^\W_])", text) for text in plain)}
    assert outside == set(SPAN_OF_A_TYPE_AND_PLAIN_WORD_OF_A_RULE)


def test_no_new_rule_speaks_against_the_class_texts():
    """The rules add cases to the taxonomy text; they must not undo it. These sentences of the taxonomy carry rules of the pass: when one changes,
    its rule must be read again."""
    assert "Maternity leave is a health fact (HEALTH_CONDITION); parental leave is OCCUPATION." in taxonomy.CLASS["HEALTH_CONDITION"].boundary
    assert "a bare 'no hit' of a screening, the politically-exposed-person flag" in taxonomy.CLASS["CRIMINAL_RECORD"].boundary
    assert "A works council seat (Betriebsrat, CSE, comité de empresa) and the membership of a professional association" in taxonomy.CLASS["POLITICAL_OR_UNION"].boundary
    assert "form line: interpreter needed: [Tigrinya]" in taxonomy.ENTITY["language_spoken"].formats  # the lead line on the interpreter fits the entity type
    assert "Weight and height stay PHYSICAL_DESCRIPTION also in a clinical text." in taxonomy.CLASS["PHYSICAL_DESCRIPTION"].definition


# The rule batch of package rules-2 (wave 3; lead decisions at gate G2: B6, B7 and "rules-2 batch"): rule start -> the new sentence, then its cases.
RULES_2 = {
    "A fact that the text denies or excludes for a person.": [
        ("A health field is such a field: its name and the word are one HEALTH span, and code gives the span the class of the field, so \"Medication: none\" "
         "is one span of the medication class",  # B7
         ["[Medication: none]", "[Implants: None]", "[Traitement en cours : aucun]", "[Medicamentos actuales: Ninguno]", "[Síntomas actuales: Ninguno]", "[Allergien: keine]",
          "[Farmaci in uso: nessuno]", "[Alergias: nenhuma]"]),
        ("A yes or a no as the value is no such word: there the term alone is the span", ["[Diabetes]: yes"]),
        # fix round: the B7 sentence and batch (c) gave two answers for a family-history field with a none (one span in 4 of 4 runs of the reviewer)
        ("A family-history field is the exception: with such a word or with a no it denies a history for the family as a group and has no span",
         ["Family history: none", "Antécédents familiaux de cancer : non"]),
        ("A conviction or a charge that the text denies with a verb has its term: the span is the term, and the negation and the verb stay outside",  # batch (d)
         ["has never been [convicted]", "no [charge] has been brought", "n'a jamais été [condamné]", "nunca ha sido [condenada]", "wurde nie [verurteilt]",
          "non è mai stato [condannato]", "nunca tinha sido [condenado] antes"]),
        # live check of the batch: with the cases above, one of two runs put the verb of a stated conviction into the span (wide_pilot3-pt-000040)
        ("A conviction that the text states keeps its span on the offence or on the sentence, and its verb stays outside", ["condenado a [dois anos de prisão com pena suspensa]"]),
    ],
    "A fact that a form states with a ticked box or with a yes": [
        ("The term can stand in the question or in the heading above the boxes, as on a form that asks for a disability",  # batch (b)
         ["Do you have a [disability]? [x] Yes", "5. [Handicap] in the line above ☒ Oui ☐ Non", "¿Tiene alguna condición de [discapacidad]? [x] Sí", "[Schwerbehinderung]: ☒ ja",
          "Ha una [disabilità]? [X] Sì", "Tem alguma [deficiência]? [x] Sim"]),
    ],
    "DATE.": [
        ("A season or a part of a year in words with its year is a DATE, as one span",  # batch (a)
         ["since [early 2020]", "depuis [début 2021]", "desde [finales de 2019] hasta el [verano de 2021]", "seit [Ende 2019]", "da [fine 2019]", "em [meados de 2020]"]),
    ],
    "OCCUPATION.": [
        ("A job title that is the value of a field or stands in a signature line is a span also where no name stands beside it: the field or the signature stands "
         "for one person",  # batch (h)
         ["Worker: [Social worker], Advice and Support Service", "Rédigé par : [assistante sociale]", "Atendido por: [trabajadora social]",
          "Der medizinische Sachverständige / [Facharzt für Psychiatrie und Psychotherapie]", "Operatore: [Assistente di Polizia]", "Elaborado por: [técnico de apoio infantil]"]),
    ],
    "An amount in a crypto currency": [
        ("The gross, the net and the paid-out line of a payslip are INCOME also where the number has no currency sign",  # batch (f)
         ["Gross pay [4,183.33]", "Net pay [3,096.64]", "Salaire brut [3 250,00]", "Net à payer [2 512,48]", "Líquido a percibir [1.742,36]", "Auszahlungsbetrag [2.488,17]",
          "Netto in busta [1.795,20]", "Líquido a receber [1.432,75]", "the other lines of a payslip without a currency sign have no label"]),
        ("The sums that a payment demand, a reminder or a dunning letter asks a person to pay are AMOUNT, not INCOME: decide the candidate as AMOUNT",  # batch (e)
         ["rent arrears: [£1,250.00]", "loyers impayés : [1 250,00 €]", "rentas impagadas: [1.250,00 €]", "Mietrückstand [1.250,00 €]",
          "Canoni di locazione non corrisposti [1.250,00 €]", "rendas em atraso: [1.250,00 €]"]),
    ],
    "HEALTH: more kinds of fact": [
        ("A history that the text denies for the family as a group is the fact of no one relative and has no span",  # batch (c)
         ["no psychiatric admissions in the family", "pas d'antécédents psychiatriques dans la famille", "sin antecedentes de suicidio en la familia",
          "keine psychischen Erkrankungen in der Familie", "in famiglia non risultano ricoveri psichiatrici né tentativi di suicidio", "sem casos de doença mental na família"]),
        ("A family-history field whose value is a none or a no is such a denial and has no span",  # fix round
         ["Family history: none", "Antécédents familiaux : aucun", "Antecedentes familiares de cáncer: no", "Familienanamnese: keine", "Anamnesi familiare: nessuna",
          "Antecedentes familiares: nenhum"]),
    ],
    "More kinds of status.": [
        # fix round: the entity type of pools-places shows the term as the span ("verse une [pension alimentaire]"), the rule of wave 2 showed the amount
        # alone. With both texts in the prompt one run labelled the terms and one did not (probe_fix.py, m-en and m-fr). One form: both are spans.
        ("The term is a span too, as the examples of INCOME show, and the amount after it is a span of its own",
         ["[maintenance] of [£350] a month", "[pension alimentaire] de [300 €]", "[embargo de nómina]: [250,00 €]", "[Unterhalt] [412,50 €] monatlich",
          "[pignoramento dello stipendio]: [180 euro] al mese", "[pensão de alimentos] de [150 €]"]),
    ],
    "Bank message": [
        ("Every amount of a bank message is an AMOUNT, also the opening and the closing balance of a statement, never an INCOME", [":60F:C260317[EUR1234,56]"]),  # B6
        ("Where the syntax writes the amount without a currency code next to it, the bare number is the span", [":61:2603180318D[250,00]NTRFNONREF"]),
    ],
}


@pytest.mark.parametrize("start, sentence, cases", [(start, sentence, cases) for start, parts in RULES_2.items() for sentence, cases in parts])
def test_the_prompt_holds_each_rule_of_the_batch_of_wave_3_once_with_its_cases(start, sentence, cases):
    text = rule(start)
    assert sentence in text and f"- {text}\n" in w.SYSTEM
    assert w.SYSTEM.count(sentence) == 1  # one rule sentence per item: the batch adds to the rules and repeats nothing
    place = text.index(sentence)
    for case in cases:
        assert case in text[place:], case


def test_the_shared_text_of_the_health_classes_stands_once_in_the_prompt():
    """Item C15 of gate G2: taxonomy.HEALTH_COMMON ends the boundary of each of the 7 annotated health classes, so the find prompt held it 7
    times (about 2,000 characters for nothing). class_text prints it once, in the head line of the family."""
    assert w.SHARED_BOUNDARY == {"HEALTH": taxonomy.HEALTH_COMMON}
    assert all(taxonomy.CLASS[name].boundary.endswith(taxonomy.HEALTH_COMMON) for name in w.MEMBERS["HEALTH"])  # the taxonomy keeps it per class
    assert w.SYSTEM.count(taxonomy.HEALTH_COMMON) == 1 and w.class_text("HEALTH").count(taxonomy.HEALTH_COMMON) == 1
    assert w.class_text("HEALTH").splitlines()[0].endswith(f"has the name HEALTH. {taxonomy.HEALTH_COMMON}")
    assert w.SYSTEM.count("a bare yes or no is never a span: the span is the condition, substance or status word") == 1


def test_a_class_of_a_family_whose_boundary_does_not_end_with_the_shared_text_is_an_error(monkeypatch):
    monkeypatch.setitem(w.SHARED_BOUNDARY, "DATE", "A text that no boundary of the DATE classes ends with.")
    with pytest.raises(ValueError, match="the boundary of DATE does not end with the shared text of its family DATE"):
        w.class_text("DATE")


# An example whose value is only a word for an empty record, after the name of its field: "Allergies: none".
EMPTY_WORD = r"(?:none|keine?|néant|aucune?|nessun[oa]|ningun[oa]|nenhum[a]?)"
EMPTY_RECORD_FIELD = re.compile(rf"^\[?[^\[\]:]+ ?: ?\[?{EMPTY_WORD}\]?$", re.IGNORECASE)
OTHER_CUT = re.compile(rf"\] ?: ?{EMPTY_WORD}\b|: ?\[{EMPTY_WORD}\]", re.IGNORECASE)  # "[Allergies]: none" and "Allergies: [none]"


def test_the_class_texts_and_the_rules_say_the_same_about_a_health_field_whose_value_is_only_none():
    """Lead decision B7. The module text of taxonomy.py and the rule on denied facts showed '[Allergies: none]' as one span; HEALTH_COMMON and
    point (7) of the module text said 'a bare yes, no or none is never a span: the span is the condition'. The model gave the one span in about
    half of the gate runs (wide_pilot3-es-000097). One form now: field and value are one span with the class of the field, as for every field
    that says that a record is empty; 'Diabetes: yes' keeps the span on the term."""
    sensitive, denied = w.paragraph("Sensitive classes."), rule("A fact that the text denies or excludes for a person.")
    for text in (taxonomy.HEALTH_COMMON, sensitive, w.SYSTEM):
        assert "yes, no or none is never a span" not in text
    assert "a bare yes or no is never a span: the span is the condition, substance or status word (Diabetes: yes -> the span is Diabetes)" in taxonomy.HEALTH_COMMON
    assert ("A field whose value is only a word for an empty record (none, keine, aucun, ninguno, nessuno, nenhum) is one span from the field name to that word, with "
            "the class of the field (Allergies: none; Medication: none)") in taxonomy.HEALTH_COMMON
    assert "as one span (Allergies: none); where the word stands alone" in sensitive and "is one span as in (2) (Medication: none)" in sensitive
    assert "[Allergies: none]" in denied and "[Medication: none]" in denied and "[Diabetes]: yes" in denied
    assert "A bare yes or no is never a span: the term of the field is the span" in rule("HEALTH: more kinds of fact")  # the yes and no rule stays
    # fix round: a family-history field with a none is the denied history of the family as a group (batch c): no span, in the class text too
    assert taxonomy.HEALTH_COMMON.endswith("(Allergies: none; Medication: none); a family-history field with such a word or with a no has no span (Family history: none).")
    assert not re.search(r"\[(?:Family history|Antécédents familiaux|Antecedentes familiares|Familienanamnese|Anamnesi familiare)[^\]]*\]", w.SYSTEM)
    for other_cut in ("[Allergies]: none", "Allergies: [none]", "[Medication]: none", "Medication: [none]", "[Implants]: None"):
        assert other_cut not in w.SYSTEM
    whole = [case for text in w.SHARPENED_RULES for case in re.findall(r"\[[^\[\]]+\]", text) if EMPTY_RECORD_FIELD.match(case)]
    # each health case of the rules is the whole field; batch 5 (item M5) took the 4 fields of a criminal record out of the 13 cases
    assert len(whole) == 9 and "[Implants: None]" in whole and "[Allergies: none]" in whole and not any(RECORD_WORD.search(case) for case in whole)
    # the other cut stands only in the 7 fields of a criminal record, where the term alone is the span (the one end rule of batch 5)
    other_cuts = [case for text in w.SHARPENED_RULES for case in re.findall(rf"\[[^\[\]]+\] ?: ?{EMPTY_WORD}\b", text, re.IGNORECASE)]
    assert len(other_cuts) == 7 and all(RECORD_WORD.search(case) for case in other_cuts) and "[Vorstrafen]: keine" in other_cuts
    assert sum(len(OTHER_CUT.findall(text)) for text in w.SHARPENED_RULES) == 7  # no other form of the other cut ("Allergies: [none]")
    for entity_type in taxonomy.ENTITY_TYPES:  # no example of an annotated class shows the other cut
        if entity_type.label_class in w.ANNOTATED:
            for form in entity_type.formats:
                if EMPTY_RECORD_FIELD.match(form.partition(": ")[2]):
                    assert taxonomy.spans_of(form) == (taxonomy.example_of(form),), (entity_type.id, form)


def test_the_class_texts_hold_the_decisions_of_the_batch_of_wave_3():
    """The class texts and the rules are one prompt (and the pool builder and the readers use the class texts alone): each decision of the lead
    at gate G2 that a rule of the batch states stands in the class text too."""
    income, amount = taxonomy.CLASS["INCOME"], taxonomy.CLASS["AMOUNT"]
    assert "a maintenance payment and a garnishment of the wages of a person" in income.definition  # batch (g)
    assert "On a payslip the gross, net and paid-out lines only, also where the number has no currency sign." in income.definition  # batch (f)
    assert "the sums that a payment demand or a reminder lists as owed (rent arrears in a reminder letter)" in income.boundary  # batch (e)
    assert "a sum owed in a payment demand" in amount.definition and "not a maintenance payment or a garnishment of wages (INCOME)" in amount.boundary
    assert "a season or a part of a year in words with its year (summer 2021, early 2020, end of 2019)" in taxonomy.CLASS["DATE"].definition  # batch (a)
    assert "a fiscal period (Q3 2025)" in taxonomy.CLASS["DATE"].boundary  # a quarter stays without a label
    occupation = taxonomy.CLASS["OCCUPATION"].definition  # batch (h)
    assert "in a field (Beruf: Elektriker), also the field of a staff member that gives no name (Worker: Social worker)" in occupation
    assert "in a signature line, under a name or alone" in occupation and "in a signature line under a name" not in occupation
    # batch (d); batch 5 (item M5) made it one end rule for every record statement, and the denied conviction is its first case
    assert ("One end rule for every record statement, stated or denied: the span is the record or offence term with its own adjectives, and the negation, the "
            "verb, the time words (previos, anteriores) and a field name that is not the term stay outside (n'a jamais été [condamné];") in taxonomy.CLASS["CRIMINAL_RECORD"].definition
    reference = taxonomy.CLASS["REFERENCE_NUMBER"].definition  # lead decision B12
    assert "the reference of a bank message (field ':20:' of a SWIFT message; MsgId, PmtInfId and EndToEndId of an ISO 20022 file)" in reference
    assert "REFERENCE_NUMBER" not in w.ANNOTATED  # a closed class: code labels it from the sheet, so the find prompt needs no rule for it


def test_the_rules_that_the_lead_confirmed_at_gate_g2_stand_as_they_were():
    """Confirmed as they are: the word of a religious practice, 'Treffer' after a sanctions check, the term of 'Zeugenschutzprogramm: nein' (the
    term of a field with a no), two recall calls, the other-ending rule."""
    assert "sie geht jeden Freitag zum [Freitagsgebet]" in rule("Membership.") and "Sanktionslistenprüfung: [Treffer]" in rule("CRIMINAL_RECORD is more than a conviction.")
    assert "im [Zeugenschutzprogramm]" in rule("CRIMINAL_RECORD is more than a conviction.") and "[Embarazo]: no" in rule("A fact that a form states with a ticked box")
    assert w.HEALTH_RECALL_CALLS == 2 and (w.MIN_STEM_WORD, w.CUT_LETTERS, w.NEW_LETTERS) == (6, 2, 4)
    assert ("A ticked \"no\", or a \"no\" as the value of the field, denies the fact for the person: the term is a span like every denied fact, and the \"no\" and the "
            "boxes stay outside") in rule("A fact that a form states with a ticked box")  # the sentences of the other two confirmed rules stand in V2_RULES


# The rule batch of pilot 5 (batch 5, lead decisions D3 and D4 of 2026-11-28; items M4, M5, M6): rule start -> the new sentence, then its cases.
BATCH_5 = {
    "A fact that the text denies or excludes for a person.": [
        # M5: three rules gave three ends for one case (agreement 0.792 on 72 and 72 spans; 17 of the 30 one-run spans are a denied record)
        ("A statement about the criminal record of a person has one end rule, whether the text states the record or denies it: the span is the record or offence "
         "term with its own adjectives, and the negation, the verb, a word of time (prior, previous, antérieur, previos, anteriores, bisher, pregresse) and a "
         "field name that is not the term stay outside", []),
        ("A status of no record keeps its span, and the span is the term alone",
         ["no [convictions]", "has no prior [criminal record]", "aucune [condamnation]", "absence d'[antécédents judiciaires]", "sin [antecedentes penales]",
          "no tiene [antecedentes penales] previos", "no constan [condenas] anteriores", "ausencia de [antecedentes]", "keine [Vorstrafen]", "nessun [precedente penale]",
          "sem [antecedentes criminais]"]),
        ("A field follows the same rule. Where its value holds a term, that term is the span and the field name stays outside",
         ["State court search: no [record] found", "Antécédents judiciaires : aucune [condamnation]", "Strafregister: keine [Eintragungen]"]),
        ("Where its value is only a word that says that the record is empty (none, keine, néant, aucun, nessuno, ninguno, nenhum), the term in the field name is "
         "the span and that word stays outside",
         ["[Criminal record]: none", "[casier judiciaire] : néant", "[Antecedentes penales]: ninguno", "[Vorstrafen]: keine", "[Eintragungen]: keine",
          "[Precedenti penali]: nessuno", "[Antecedentes criminais]: nenhum"]),
        ("In a field of another class whose value is only such a word, the span runs from the term in the field name to that word", ["[Allergies: none]"]),
    ],
    "CRIMINAL_RECORD is more than a conviction.": [
        # M5: 'trois ans d'emprisonnement' with and without ', dont dix-huit mois assortis d'un sursis probatoire' (2 pairs of the gate)
        ("A sentence is one span with all its parts where they stand together, not its first part alone: the kind and the length of the penalty and the part of "
         "it that is suspended",
         ["[three years' imprisonment, 18 months of it suspended]", "une peine de [deux ans d'emprisonnement, dont un an assorti d'un sursis probatoire]",
          "[dos años de prisión, con suspensión de la ejecución de la pena]", "[zwei Jahre Freiheitsstrafe, davon ein Jahr auf Bewährung]",
          "[tre anni di reclusione, di cui uno con pena sospesa]", "[três anos de prisão, dos quais um com pena suspensa]"]),
        # M5: 7 measure terms that one run only found (a proposed 'sursis probatoire', 'contrôle judiciaire' and 'détention provisoire' named in passing)
        ("A measure is a span also where a court, a prosecutor or a report only proposes it or asks for it for the person, and where the text names it in passing",
         ["the report recommends a [community order]", "le parquet requiert un [sursis probatoire]", "pendant son [contrôle judiciaire]",
          "se propone la [prohibición de aproximarse a la víctima]", "die Staatsanwaltschaft beantragt ein [Fahrverbot]", "il PM chiede gli [arresti domiciliari]",
          "propõe-se a [proibição de conduzir veículos]"]),
    ],
    "OCCUPATION.": [
        # M6: 5 known misses in 100 blind documents (87% labelled): a title alone in a closing signature block, a second mention under the name, a witness field
        ("The closing signature block of a letter or a report is such a place, under the name or alone, also where the same title has a span higher up in the text, "
         "and the whole title is the span",
         ["Yours sincerely, / [Consultant Physician]", "Hélène Garnier / [Éducatrice spécialisée]", "Marta Lozano Vera / [Técnica de inserción laboral]",
          "Mit freundlichen Grüßen / Jörg Albers / [Bewährungshelfer]", "Distinti saluti / [Assistente sociale]", "Atenciosamente, / [Técnica superior de reinserção social]"]),
        ("A field that describes a person by the job is such a field too, and the employer after the title stays outside",
         ["Witness 2: [manager] of the shop next door", "Témoin 1 : [serveuse] au café d'en face", "Testigo 2: [encargado] del bar vecino",
          "Zeuge 1: [Verkäuferin] im Kiosk nebenan", "Testimone 2: [barista] del locale accanto", "Testemunha 1: [gerente] da loja ao lado"]),
        # M6: 'der [Generalanwalt] X' had a span, 'die Rechtsanwältin X' and 'instrumentista X' had none: one rule
        ("A job noun written in full right before the name of the person is the job of that person and is a span, like the job after the name",
         ["[nurse] Jane Hall", "l'[avocate] Claire Morel", "la [enfermera] Lucía Ramos", "der [Generalanwalt] Jonas Brandt", "l'[infermiere] Paolo Riva",
          "[instrumentista] Rui Calado"]),
        ("A short title or a form of address before a name is none (Dr., Prof., Me, Ing., Avv., Herr, Mme, Sr.)", []),
    ],
    "HEALTH in a text about one patient.": [
        # M6: 13 known misses of MEDICAL_PROCEDURE in 100 blind documents (77% labelled): 'hemograma', 'función hepática', 'Controllo pressorio', 'Stents'
        ("A test, an examination or a check of the patient that a sentence names without a value is a span, the name of the test alone, where the text says that "
         "it was done, is ordered or is planned",
         ["the [full blood count] and the [liver function tests] are in the attached report", "un [bilan rénal] de contrôle est prévu",
          "se solicitó [hemograma] y [perfil hepático]", "[Kontroll-EKG] in drei Monaten", "[controllo pressorio] fra quattro settimane",
          "recomenda-se [avaliação neuropsicológica]"]),
        ("A line that says only that the test is normal stays without a span, and a visit or a check-up without the name of a test too", []),
        ("A later, shorter mention of a procedure, a device or a test of the patient is a span like the first",
         ["[pacemaker implantation] ... the [pacemaker] was checked", "[prothèse totale de hanche] ... la [prothèse] est en place",
          "[marcapasos bicameral] ... el [marcapasos] funciona bien", "[Stentimplantation] ... Lage des [Stents] regelrecht", "[protesi d'anca] ... la [protesi] è stabile",
          "[cateterismo cardíaco] ... após o [cateterismo]"]),
    ],
    "Names of places and organisations are easy to miss": [
        # M4: 'born and raised in regional New South Wales' (wide_pilot5-en-004274); the kind code reads the cue (wide_kinds.birth_place_cue)
        ("A place after a birth cue is a span like every other place, the name alone",
         ["born and raised in regional [Queensland]", "née et élevée à [Roubaix]", "nació y creció en la provincia de [Mendoza]", "geboren und aufgewachsen in [Kassel]",
          "nato e cresciuto a [Bari]", "nasceu e cresceu em [Joinville]"]),
    ],
}


@pytest.mark.parametrize("start, sentence, cases", [(start, sentence, cases) for start, parts in BATCH_5.items() for sentence, cases in parts])
def test_the_prompt_holds_each_rule_of_batch_5_once_with_its_cases(start, sentence, cases):
    text = rule(start)
    assert sentence in text and f"- {text}\n" in w.SYSTEM
    assert w.SYSTEM.count(sentence) == 1
    place = text.index(sentence)
    for case in cases:
        assert case in text[place:], case


# The examples of a record statement that the find prompt showed with another end before batch 5 (rules (b) and (c) of the lead ruling).
OTHER_ENDS_OF_A_RECORD = ("[no convictions]", "[sin antecedentes penales]", "[keine Vorstrafen]", "[nessun precedente penale]", "[Eintragungen: keine]",
                          "[Vorstrafen: keine]", "[casier judiciaire : néant]", "[Antecedentes penales: ninguno]")
# A span case that starts with a negation word, holds a field with its value, or ends with a time word of a record statement.
NOT_THE_RECORD_TERM = re.compile(
    r"^(?:no|not|never|sin|ningun[oa]?|keine?|nie|aucune?|sans|nessun[oa]?|senza|sem|nenhum[a]?|nunca|absence|ausencia|ausência)\b|: ?\S"
    r"|\b(?:prior|previous|previos|previas|anteriores|antérieure?s?|bisher|precedenti|pregress[ei])$", re.IGNORECASE)
RECORD_WORD = re.compile(r"convict|record|condamn|casier|antécédent|antecedente|condena|vorstraf|eintrag|precedent|condann|verurteil", re.IGNORECASE)


def test_no_rule_shows_a_record_statement_with_another_end():
    """Batch 5, item M5 (lead decision D3). Before: 'A record status that has no term of its own is one span with its negation' and 'the span
    runs from the term in the field name to that word' for a criminal record, beside 'the negation and the verb stay outside'."""
    rules = " ".join(w.SHARPENED_RULES)
    for case in OTHER_ENDS_OF_A_RECORD:
        assert case not in rules, case
    assert "A record status that has no term of its own is one span with its negation" not in rules
    assert "Where the value of a field says that a record is empty" not in rules
    record_cases = [case for case in re.findall(r"\[([^\[\]]+)\]", rules) if RECORD_WORD.search(case)]
    assert len(record_cases) == 27 and not [case for case in record_cases if NOT_THE_RECORD_TERM.search(case)]
    # the rule on denied facts keeps its two sentences on a conviction (RULES_2), and they stand after the one end rule
    denied = rule("A fact that the text denies or excludes for a person.")
    assert denied.index("has one end rule") < denied.index("A conviction or a charge that the text denies with a verb") < denied.index("A status of no record")


def test_the_new_health_and_job_cases_do_not_undo_a_no_span_case_of_the_same_rule():
    """Batch 5, item M6: the risk that the lead names is over-labelling. The no-span cases beside the new span cases stay."""
    health, job = rule("HEALTH in a text about one patient."), rule("OCCUPATION.")
    assert "A line that says only that an organ or a result is normal has no span: Abdomen blando y depresible; Hemograma sin alteraciones; Spirometrie unauffällig." in health
    assert "A word for a medical paper or a visit without its content states no fact: portare i referti; l'ordonnance; der Arztbrief; a check-up next week." in health
    assert "as the subject or the object of a sentence it stands in place of the person and has no label (une infirmière de [41 ans] a appelé)" in job
    assert "is a role noun: no label." in job and job.index("A job noun written in full right before the name") < job.index("A word for the part that a person has")
    assert "check FBC" not in w.SYSTEM  # an instruction to another physician is not shown as a span case: the lead read it as a weak miss


# The fix rounds of batch 5: the points that the reviewers found open between two sentences of the prompt. Rule start -> the text that settles it.
BATCH_5_FIXES = [
    # M4: in batch 5 the French and the Italian case had no cue of code (the kind call of the model typed them), so the rule says nothing about
    # code. Since the final step (item 1) code has a cue for all six cases
    ("Names of places and organisations are easy to miss",
     "A place after a birth cue is a span like every other place, the name alone: born and raised in regional [Queensland]; née et élevée à [Roubaix];"),
    # M5: 'Permis de conduire : suspendu 6 mois' fitted 'the field name stays outside' and 'one span from the term to its value'
    ("A fact that the text denies or excludes for a person.",
     "[Antecedentes criminais]: nenhum. The one exception to the end rule is a field of licence points or of a driving ban with a count or a length as its "
     "value: it is one span from the field name to its value, as the rule on CRIMINAL_RECORD shows. In a field of another class"),
    ("CRIMINAL_RECORD is more than a conviction.",
     "[Permis de conduire : suspendu 6 mois]. Such a field is the one exception to the end rule of a record statement, where a field name stays outside: the "
     "measure and its count or its length stand on the two sides of the colon. The stated status"),
    # M6: 'la doctora X', 'il professor X' and 'Maître X' were a job noun in full (span) and a title before a name (none). Round 2: the titles in full
    # are a closed list of three, so that 'l'avvocato X' and 'el ingeniero X' fit one sentence only (Avv. and Ing. are in the list of short titles)
    ("OCCUPATION.",
     "is none (Dr., Prof., Me, Ing., Avv., Herr, Mme, Sr.), and three titles written in full are none too, in the forms of every language: Doctor, Professor "
     "and Maître (Doctor Amy Reid; le docteur Lefèvre; la doctora Elena Vidal; Professor Lang; il professor Carlo Neri; a doutora Rita Faria; Maître Dupont). "
     "Every other job noun in full before a name is a span, also where its short form is a title: l'[avvocato] Dario Conti; el [ingeniero] Luis Pérez; die "
     "[Rechtsanwältin] Karin Vogt. A word for the part"),
    # M6: an order to the staff was 'a test that is ordered' (span) and 'an instruction' (rule (1) of the sensitive classes: no label). Round 2: the
    # French case had the form of a plan ('glycémie à recontrôler à 22 h'); a request has a word of address, a plan line has none and keeps its span.
    # Final step, item 8: the sentence on the specialty of a visit (P3) and the scope of the request rule (P4) stand inside this text
    ("HEALTH in a text about one patient.",
     "and a visit or a check-up without the name of a test too. The specialty that a visit names is a span: Consulta de acompanhamento em [pediatria]. "
     "A request that the text addresses to the staff (please, bitte, merci de) is an instruction and "
     "has no span: please repeat the U&E tomorrow; bitte Blutdruck alle 4 Stunden kontrollieren; merci de recontrôler la glycémie à 22 h. This holds for a "
     "test or a check only: a drug, a device and a procedure that was done keep their span in a request. A plan line of a note "
     "or a letter that names the test is no request: the test is planned and is a span (Plan: repeat [FBC] in one week; Procedere: [Langzeit-EKG] ambulant; "
     "Plan: [ecografía abdominal] en un mes). A later, shorter mention"),
    # M5, round 2: 'Background check: no records found' fitted the field with a term in its value (span) and the bare no hit of a screening (none)
    ("A fact that the text denies or excludes for a person.",
     "Strafregister: keine [Eintragungen]. A bare no hit of a screening holds no record term and has no span, as the rule on CRIMINAL_RECORD says "
     "(Sanctions screening: no hit). Where its value is only a word"),
]


@pytest.mark.parametrize("start, text", BATCH_5_FIXES)
def test_the_fix_round_of_batch_5_settles_each_point_that_two_sentences_of_the_prompt_left_open(start, text):
    assert text in rule(start) and w.SYSTEM.count(text) == 1


def test_only_a_test_loses_the_span_of_a_later_mention_on_a_line_that_says_that_it_is_normal():
    """Batch 5, item M6, fix round 2. Fix round 1 wrote 'except on a line that says only that it is normal' before the six span cases of a later mention,
    and four of them are a line that says that a device is right ('Lage des [Stents] regelrecht'; 'Stents' is the lead's example of the second short
    mention). The exception is now a sentence of its own, on a test only, after the six cases."""
    health = rule("HEALTH in a text about one patient.")
    assert "except on a line that says only that it is normal" not in w.SYSTEM
    sentence = ("A later, shorter mention of a procedure, a device or a test of the patient is a span like the first, also on a line that says that the device "
                "sits right or works: ")
    exception = "Only a test on a line that says only that the test is normal stays without a span there: se solicitó [hemograma] ... Hemograma sin alteraciones. "
    assert w.SYSTEM.count(sentence) == 1 and w.SYSTEM.count(exception) == 1
    later = health[health.index(sentence) + len(sentence):health.index(exception)].rstrip(". ").split("; ")
    assert len(later) == 6 and all(re.fullmatch(r"\[[^\[\]]+\] \.\.\. [^\[\]]*\[[^\[\]]+\][^\[\]]*", case) for case in later)
    assert "[Stentimplantation] ... Lage des [Stents] regelrecht" in later and "[marcapasos bicameral] ... el [marcapasos] funciona bien" in later
    # no span case of a later mention is a line of the no-span list of the same rule, or uses its word for normal
    listed = "A line that says only that an organ or a result is normal has no span: "
    normal = health[health.index(listed) + len(listed):].split(". ")[0].split("; ")
    assert normal == ["Abdomen blando y depresible", "Hemograma sin alteraciones", "Spirometrie unauffällig"]
    for case in later:
        line = case.split(" ... ")[1].replace("[", "").replace("]", "")
        assert not [word for word in ("sin alteraciones", "unauffällig", "blando y depresible", "normal") if word in line.lower()], case
    # the one later mention without a span is a line of that list, and its first mention is a span case of the sentence on a test without a value
    assert exception.split(" ... ")[1].rstrip(". ") in normal and "se solicitó [hemograma] y [perfil hepático]" in health


def test_the_rule_on_places_does_not_say_that_code_types_every_birth_place_case():
    assert "code gives it the class of a place of birth" not in w.SYSTEM


# The ONE small text step of the final step (item 8, lead decision E3 of 2026-11-28; points P1 to P4 of the lead file): rule start -> the new
# sentence, then its cases. No gate has measured these sentences when the step ends: the paired gate on the 300 pilot-5 documents does.
FINAL_STEP = {
    "OCCUPATION.": [
        # P1: 'Advocate General' had a span at 16 of 51 places of pilot 5b, and in capitals before a name at 7 of 25
        ("The same holds in a heading in capitals, where a form of address can stand between the job noun and the name",
         ["OPINION OF [ADVOCATE GENERAL] BELL", "CONCLUSIONS DE L'[AVOCAT GÉNÉRAL] M. VINCENT", "SCHLUSSANTRÄGE DES [GENERALANWALTS] KAISER",
          "CONCLUSIONES DE LA [ABOGADA GENERAL] SRA. RUIZ", "CONCLUSIONI DELL'[AVVOCATO GENERALE] RIVA", "CONCLUSÕES DO [ADVOGADO-GERAL] SOUSA"]),
        # P2: a closing title line alone had a span at 8 of 29 places with an article and at 11 of 14 without (one reader); the 6 cases of batch 5 had none
        ("A title with an article is a span there too, and the article stays outside",
         ["Die [Gerichtsschreiberin]", "O [Juiz de Direito]", "L'[Ufficiale di polizia giudiziaria]", "Pela Primeira Outorgante, a [gerente]"]),
        ("A role noun alone in a closing line has no label either: Il dichiarante; La locataire; Le vendeur; Die Vorsitzende", []),
    ],
    "HEALTH in a text about one patient.": [
        # P3: 4 of the 9 MEDICAL_PROCEDURE misses of the blind read of pilot 5b are group words; 'Control renal' and 'pediatria' fitted two sentences
        ("A group word for tests is a test name too",
         ["se aplicaron [pruebas psicométricas]", "[Estudios de sangre] pendientes", "confirmed on [serology]", "somministrazione di [test standardizzati di personalità]"]),
        ("A word for a control stays outside the span", ["Kontrolle der [Nierenwerte]", "contrôle de la [glycémie]"]),
        ("Only a control word that is one word with the test, or has just an adjective after it, stays inside",
         ["[Kontroll-EKG]", "[controllo pressorio]", "[Control renal]"]),
        ("The specialty that a visit names is a span", ["Consulta de acompanhamento em [pediatria]"]),
        # P4: the request rule said 'has no span' with no limit to tests ('Please continue the oral antibiotic for five more days')
        ("This holds for a test or a check only: a drug, a device and a procedure that was done keep their span in a request", []),
    ],
}


@pytest.mark.parametrize("start, sentence, cases", [(start, sentence, cases) for start, parts in FINAL_STEP.items() for sentence, cases in parts])
def test_the_prompt_holds_each_sentence_of_the_text_step_of_the_final_step_once_with_its_cases(start, sentence, cases):
    text = rule(start)
    assert sentence in text and w.SYSTEM.count(sentence) == 1
    place = text.index(sentence)
    for case in cases:
        assert case in text[place:], case


# Where each new sentence stands: rule start -> (the words right before it, the first words of the sentence, the words right after it).
FINAL_STEP_PLACES = [
    ("OCCUPATION.", "[instrumentista] Rui Calado. ", "The same holds in a heading in capitals", "SOUSA. A short title or a form of address before a name is none"),
    ("OCCUPATION.", "[Técnica superior de reinserção social]. ", "A title with an article is a span there too",
     "a [gerente]. A field that describes a person by the job is such a field too"),
    ("OCCUPATION.", "is a role noun: no label. ", "A role noun alone in a closing line has no label either", "Le vendeur; Die Vorsitzende."),
    ("HEALTH in a text about one patient.", "recomenda-se [avaliação neuropsicológica]. ", "A group word for tests is a test name too",
     "[Control renal]. A line that says only that the test is normal stays without a span"),
]


@pytest.mark.parametrize("start, before, first_words, after", FINAL_STEP_PLACES)
def test_each_sentence_of_the_text_step_stands_beside_the_sentence_that_it_sharpens(start, before, first_words, after):
    text = rule(start)
    assert before + first_words in text and after in text[text.index(first_words):]


def test_the_text_step_of_the_final_step_changes_two_rules_and_the_recall_paragraph_only():
    """Lead ruling for item 8: ONE small text step; no new rule for CRIMINAL_RECORD, for the modifiers of HEALTH or for the composition of a family.
    The rules that the step does not name keep the length that they had before it (batch 5)."""
    lengths = {text.split(".")[0]: len(text) for text in w.SHARPENED_RULES}
    assert len(w.SHARPENED_RULES) == 21
    assert lengths["CRIMINAL_RECORD is more than a conviction"] == 3944 and lengths["A fact that the text denies or excludes for a person"] == 3763
    assert lengths["HEALTH: more kinds of fact about one person, in every kind of document"] == 3005
    assert lengths["HEALTH: where a span ends, and what is none"] == 2824 and lengths["More kinds of status"] == 1124
    added = len(rule("OCCUPATION.")) - 3946 + len(rule("HEALTH in a text about one patient.")) - 3729
    assert 0 < added < 1700  # the step is small
    assert rule("OCCUPATION.").endswith("has no label either: Il dichiarante; La locataire; Le vendeur; Die Vorsitzende.")  # the role nouns end the rule


def test_the_recall_step_names_a_test_without_a_value_as_the_fourth_kind_that_is_missed_most():
    """Final step, item 8, P3: 6 of the 9 MEDICAL_PROCEDURE misses of the blind read of pilot 5b are in documents that had the recall step, and a
    test named without a value was none of its three kinds."""
    recall = w.SYSTEM.split(f'the message starts with "{w.RECALL_HEAD}"')[1]
    assert "Four kinds are missed most. (1) A finding that the text denies or excludes for the person." in recall and "Three kinds are missed most" not in w.SYSTEM
    assert ("y [deterioro funcional laboral parcial]. (4) A test or an examination that the text names without a value, where it was done, is ordered or is "
            "pending, as the HEALTH rule above says: [Estudios de sangre] pendientes; confirmed on [serology]. The use of tobacco, alcohol or drugs") in recall
    assert [number for number in ("(1)", "(2)", "(3)", "(4)", "(5)") if f" {number} " in recall] == ["(1)", "(2)", "(3)", "(4)"]


# ---- candidates -------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, value", [
    ("Receipt date: 20 October 2023, paid", "20 October 2023"),
    ("Namur, le 2 avril 2021, 16h40", "2 avril 2021"),
    ("Toledo, 8 de junio de 2020", "8 de junio de 2020"),
    ("Datum: 25. Juni 2020, 16:23 Uhr", "25. Juni 2020"),
    ("Seit dem 2. Juni fällt die Heizung aus", "2. Juni"),
    ("Data: 28 aprile 2020  ore 08:43", "28 aprile 2020"),
    ("vigora desde 24 de setembro de 1985, e", "24 de setembro de 1985"),
    ("dated November 3, 1954.", "November 3, 1954"),
    ("it's Monday, July 7. Almost", "July 7"),
    ("En juin 2022, le tribunal", "juin 2022"),
    ("união de facto desde 02/2023 (não", "02/2023"),
    ("Evento del 2022-05-13 (intervento)", "2022-05-13"),
    ("Il 17/07/2024 il sistema", "17/07/2024"),
    ("2020-07-25 10:21:04 INFO  [auth] login", "2020-07-25 10:21:04"),
    ("at 2026-11-24T09:14:07+01:00 the job", "2026-11-24T09:14:07+01:00"),
    ('- [24/Nov/2026:09:14:07 +0100] "GET /', "24/Nov/2026:09:14:07 +0100"),
    ("Nov 24 09:14:07 host sshd[411]: ok", "Nov 24 09:14:07"),
    ("19.06.2020 10:58:02 INFO  [auth]", "19.06.2020 10:58:02"),
    ("[26/06/2025, 16:56] Aline: Boa tarde", "26/06/2025, 16:56"),
    ("DTSTAMP:20221128T081500Z", "20221128T081500Z"),
    ("DTSTART:20221129T100000", "20221129T100000"),
    ("Membership share (one-off)    EUR 250.00", "EUR 250.00"),
    ("le remboursement de 23,90 euros a ete valide", "23,90 euros"),
    ("Gastos de gestión 12,50 €", "12,50 €"),
    ("rent arrears stand at £1,870 with", "£1,870"),
    ("salário de R$ 4.250,00 por mês", "R$ 4.250,00"),
    ("Schulden: 6.800 Euro Ratenkredit", "6.800 Euro"),
    ("demandé 1 500 euros pour", "1 500 euros"),
    ("Montant: 0,0042 BTC", "0,0042 BTC"),  # an amount in a crypto currency was no candidate (wide_pilot-fr-000082)
    ("Comisión de red = 0,00002 BTC", "0,00002 BTC"),
    ("sent 1.5 ETH to the wallet", "1.5 ETH"),
    ("solde de 1\u00a0250,30\u00a0€ ce jour", "1\u00a0250,30\u00a0€"),
])
def test_a_date_or_an_amount_is_a_candidate(text, value):
    assert strings(text, w.candidates(text, [])) == [("?1", value)]


@pytest.mark.parametrize("lang, month", [(lang, month) for lang, months in train_sheets.MONTHS.items() for month in months] + [("de", "Jänner"), ("de", "Feber")])
def test_every_month_name_of_the_six_languages_makes_a_date_candidate(lang, month):
    """Fix round: MONTH had no "septiembre" and no "octubre" (the generator writes both: train_sheets.MONTHS), and not the Austrian "Jänner" and "Feber"."""
    link = "de " if lang in ("es", "pt") else ""
    for text, value in ((f"desde el 12 {link}{month} {link}2025, y", f"12 {link}{month} {link}2025"), (f"im {month} 2024 kam", f"{month} 2024"),
                        (f"vom 3 {link}{month} an", f"3 {link}{month}")):
        assert strings(text, w.candidates(text, [])) == [("?1", value)], text
    stamp = f"12 {link}{month} {link}2025, 17:53 h"
    assert strings(f"Fecha: {stamp} |", w.date_spans(sheet(), f"Fecha: {stamp} |", [])) == [("DATE", stamp)]  # a full date in words with its clock time


@pytest.mark.parametrize("text, value", [
    ("Entrega el 30 de noviembre. Luego", "30 de noviembre"), ("le 3 mars. Ensuite", "3 mars"), ("am 12. Mai. Danach", "12. Mai"), ("on 4 July. Then", "4 July"),
    ("il 9 settembre. Poi", "9 settembre"), ("em 2 de fevereiro. Depois", "2 de fevereiro"), ("in March 2024. Then", "March 2024"), ("im März 2024.", "März 2024"),
    ("le 12 avr. 2024", "12 avr. 2024"), ("am 3. Sept. 2024", "3. Sept. 2024"), ("Stand 5. Dez.", "5. Dez."), ("on 3 Nov. we met", "3 Nov."), ("el 8 dic. salió", "8 dic."),
])
def test_the_dot_after_a_month_is_in_a_candidate_only_after_a_short_form(text, value):
    """Fix round of wave 1, measured on 11,725 documents: 187 of 35,693 date candidates ended with a dot. In 124 the month was a full name before the
    period of its sentence, and the model had to answer NONE and quote the date again; in 59 the dot was the one of a short form ("avr.")."""
    assert [text[span.start:span.end] for span in w.candidates(text, [])] == [value]


@pytest.mark.parametrize("text", ["el septo nasal 12", "3 octavos de final", "12 feberhaft", "3 jäh 2024"])
def test_a_word_that_only_starts_like_a_month_is_no_candidate(text):
    assert w.candidates(text, []) == []


@pytest.mark.parametrize("text", [
    "Time issued: 14:19", "client=11.0.2 build 7", "IVA (21 %) incluida", "le colis de 3 volumes", "tel. 06 12 34 56 78", "D.Lgs. 81/2008, art. 41",
    "Prot. 2019/10/19-0609", "ref 1723067005", "he may come in May", "Pressione arteriosa 135/85 mmHg", "Barcode 2034883526898", "id 20221129T1000001",
    "Actif: BTC", "pair BTC/EUR", "block 0042 of the BTC chain",
])
def test_a_look_alike_is_no_candidate(text):
    assert w.candidates(text, []) == []


# ---- dates that code labels by their shape ------------------------------------------------------------------------

@pytest.mark.parametrize("text, value", [
    ("11-29 09:14:02.113  1842  1842 I ConsultApp: Start", "11-29 09:14:02.113"),  # wide_pilot-de-000039: about 30 lines without a label
    ("MSH|^~\\&|AMBULATORIO|ASL|REGIONE|20220227101500||ADT^A04", "20220227101500"),  # HL7, wide_pilot-it-000178
    ("EVN|A04|202202271015", "202202271015"),
    ("\"ts\":\"2025-03-04T10:22:01Z\"}", "2025-03-04T10:22:01Z"),
    ("at 2026-11-24T09:14:07+01:00 the job", "2026-11-24T09:14:07+01:00"),
    ("2020-07-25 10:21:04,113 INFO  [auth] login", "2020-07-25 10:21:04,113"),
    ('- [24/Nov/2026:09:14:07 +0100] "GET /', "24/Nov/2026:09:14:07 +0100"),
    ("Nov 24 09:14:07 host sshd[411]: ok", "Nov 24 09:14:07"),
    ("Nov  4 09:14:07 host sshd[411]: ok", "Nov  4 09:14:07"),
    ("DTSTAMP:20221128T081500Z", "20221128T081500Z"),
    ("19.06.2020 10:58:02 INFO  [auth]", "19.06.2020 10:58:02"),
    ("[26/06/2025, 16:56] Aline: Boa tarde", "26/06/2025, 16:56"),
    ("24.11.26 09:14 Anruf", "24.11.26 09:14"),
    ("Data stampa: 20/12/2025", "20/12/2025"),  # wide_pilot-it-000114: a print date had no label
    ("declino cognitivo lieve (reg. nuova, 27/12/2024)", "27/12/2024"),
    ("Report date: 02/22/2022", "02/22/2022"),  # month first
    ("Ausgestellt am: 3.4.2024.", "3.4.2024"),
    ("Evento del 2022-05-13 (intervento)", "2022-05-13"),
    ("2023-03-15;Paris;12", "2023-03-15"),
    ("2023-03-15,12.50,Paris", "2023-03-15"),
    # wide_pilot2: the clock time stood outside the DATE span in 27 of 28 mail header lines with a month word
    ("Date: Tue, 3 Mar 2026 09:14:02 +0100", "3 Mar 2026 09:14:02 +0100"),
    ("Date: Thu, 04 Dec 2025 14:12:08 GMT", "04 Dec 2025 14:12:08 GMT"),
    ("Date: Fri, 19 May 2023 14:12", "19 May 2023 14:12"),
    ("> On Wed, 2 Apr 2025 16:15 -0400, Support Coordinator wrote:", "2 Apr 2025 16:15 -0400"),
    ("Date : lundi 30 septembre 2024, 09:42", "30 septembre 2024, 09:42"),
    ("Date: Di, 19. April 2022 09:14", "19. April 2022 09:14"),
    ("Fecha: miércoles, 12 de noviembre de 2025, 17:53 h", "12 de noviembre de 2025, 17:53 h"),
    ("Date: 25 de outubro de 2022, 16:53", "25 de outubro de 2022, 16:53"),
    ("Date: ven 24 feb 2023, 08:47", "24 feb 2023, 08:47"),
    ("sent April 12, 2023 09:14 by the desk", "April 12, 2023 09:14"),
    ("Dictation, Griffith, 10 September 2026, 9:40 am", "10 September 2026, 9:40 am"),
    # wide_pilot2: AM or PM stood outside the span in every line of 4 chats
    ("[9/23/26, 8:58 PM] Ngozi: hi", "9/23/26, 8:58 PM"),
    ("[9/23/26, 8:58\u202fPM] Ngozi: hi", "9/23/26, 8:58\u202fPM"),
    ("[14/08/2023, 9:23:57 AM] Support: Can we", "14/08/2023, 9:23:57 AM"),
    ("> 22/01/2022, 7:02 a. m. - Sergio: Buenos días", "22/01/2022, 7:02 a. m."),
    # wide_pilot2-es-000108, de-000006, fr-000148: a time with its unit
    ("[15/01/2023, 21.28 h] Me: Buenas noches", "15/01/2023, 21.28 h"),
    ("Date: Di, 07.04.2026, 13.56 Uhr", "07.04.2026, 13.56 Uhr"),
    ("Export vom 09.10.2024, 14:32 Uhr", "09.10.2024, 14:32 Uhr"),
    ("Commentaire 1 - Émile Gomes, 29.06.2022, 08h42", "29.06.2022, 08h42"),
    ("event_time        : 2024-02-05 09:14:22 UTC", "2024-02-05 09:14:22 UTC"),
    # the clock time is not a part of the stamp: after a word, as the start of a range, before a word that only starts like AM, without its unit
    ("Le 30/09/2024 à 08:55, la demandeuse a écrit :", "30/09/2024"),
    ("Erstellt am 21.05.2026 um 08:12 Uhr", "21.05.2026"),
    ("Gary Kim, 24/2/2022, 4:00-16:00. See you then", "24/2/2022"),
    ("due on 24/11/2026 9:40 amount 12", "24/11/2026 9:40"),
    ("Besuch 12.03.2024, 14.30 Zimmer 4", "12.03.2024"),
])
def test_code_labels_a_time_stamp_with_a_day_and_a_full_date_in_digits(text, value):
    assert strings(text, w.date_spans(sheet(), text, [])) == [("DATE", value)]


@pytest.mark.parametrize("text", [
    "client 1.22.39 and 10.21.19", "Software build = 4.2.7496.4736", "release 10.12.2024.1", "build 2023.11.01",  # version and build numbers
    "host 192.168.10.24 and 10.12.20.24", "2001:db8::2024:11:24",  # IP addresses
    "total 12.03 EUR, 1.250,30 €, 20.12 %", "Importo 2024,00",  # amounts
    "tel. 06.12.20.24.11", "+49 30 2024-0312", "Tel. 030 12-03-2024-17",  # phone numbers
    "order 12-03-2024-0017", "ORD-2024-03-12-0042", "ref 20240312-0042", "ticket 202403121015-7", "id 20221129T1000001", "Barcode 2034883526898",  # order numbers
    "ref 1723067005", "Prot. 2019/10/19-0609", "scan_2024-03-12.pdf", "backup 2024-03-12.tar", "https://example.org/2024-03-12",  # ids, file names, a URL path
    "Time issued: 14:19", "open 09:14:02 to 17:00", "24.11.26", "02/2023", "12/27",  # a clock time alone, a short year, a month with a year
    "From 3c9e1a7b Mon Sep 17 00:00:00 2001",  # the fixed first line of a git patch
    "22 August 2025 and 3. März 2024",  # dates in words stay with the model
    "le 3 mars 2026 à 12:30", "on 3 March 2026 at 9:40 am", "3 Mar 09:14", "March 2026 09:14",  # also before a word and a clock time, and without a full day
    "20240312", "310611", "990230101500", "20221345101500",  # 8 and 6 digits; no valid day and time
])
def test_code_labels_no_look_alike_of_a_date(text):
    assert w.date_spans(sheet(), text, []) == []


def test_the_date_and_time_regexes_stand_in_date_shapes():
    """Round 5: wide_kinds and wide_kind_model need the shapes without the annotator and its prompt. The annotator uses the same objects."""
    assert date_shapes.__file__.endswith("date_shapes.py") and not hasattr(date_shapes, "taxonomy")  # the module imports only `re`
    for name in ("DATE", "CODE_DATE", "FULL_DAY", "EDIFACT_DATE", "GERMAN_AM", "DAY_WITHOUT_YEAR"):
        assert getattr(w, name) is getattr(date_shapes, name), name
    # WORD_DAY too: the annotator does not use it, and wide_write reads it from date_shapes since the fix round
    for name in ("MONTH", "CLOCK", "DAY", "TIME", "ZONE", "MERIDIEM", "HOUR_UNIT", "ENGLISH_MONTH", "YEAR", "MM", "DD", "HH", "SIXTY", "HOUR", "WORD_DAY"):
        assert isinstance(getattr(date_shapes, name), str) and not hasattr(w, name), name  # one home for each part
    assert date_shapes.CODE_DATE.fullmatch("2026-11-24T09:14:07+01:00") and date_shapes.FULL_DAY.fullmatch("24/11/2026")
    assert date_shapes.numeric_day(date_shapes.YEAR) in date_shapes.FULL_DAY.pattern


def test_in_a_german_text_am_after_a_clock_time_is_no_part_of_the_stamp():
    """ "am" is AM in "9:40 am" and a preposition in "9:40 am Bahnhof": in a German text the lower-case word stays outside."""
    text = "Abfahrt 24.11.2026 9:40 am Bahnhof, Ankunft 24.11.2026 9:55 AM"
    german = WideSheet(id="s1", lang="de", country="DE", document_type="health_discharge_summary", writer="claude-haiku-5-5", words=50, date="2025-08-22",
                       topic="a visit", persons=[], values=[])
    assert strings(text, w.date_spans(german, text, [])) == [("DATE", "24.11.2026 9:40"), ("DATE", "24.11.2026 9:55 AM")]
    assert strings(text, w.date_spans(sheet(), text, [])) == [("DATE", "24.11.2026 9:40 am"), ("DATE", "24.11.2026 9:55 AM")]


@pytest.mark.parametrize("text", [
    "Nosso caçula, que tem 3 meses, mede 57 cm e nasceu em 13-01-2023.",  # wide_pilot2-pt-000113: a date_event of the sheet as a birth date
    "Born on 13/01/2023 in Leeds.", "DOB: 13/01/2023", "Date of birth 13/01/2023", "née le 13/01/2023 à Lyon", "Date de naissance : 13/01/2023",
    "nacida el 13/01/2023", "Fecha de nacimiento: 13/01/2023", "geboren am 13.01.2023", "geb. 13.01.2023", "Geburtsdatum: 13.01.2023",
    "nato il 13/01/2023", "Data di nascita: 13/01/2023", "nascido a 13/01/2023", "Data de nascimento: 13/01/2023",
])
def test_a_date_of_the_sheet_after_a_birth_cue_rejects_the_document(text, monkeypatch):
    calls = answers(monkeypatch)
    date = next(value for value in ("13-01-2023", "13/01/2023", "13.01.2023") if value in text)
    with pytest.raises(Rejected, match="DATE after a birth cue") as problem:
        w.annotate(None, SHEET, text, [span_of(text, date, "DATE")])
    assert not isinstance(problem.value, w.NotPlaced) and not calls  # no model call was made
    with pytest.raises(Rejected, match="DATE after a birth cue"):  # the same for a date that code labels by its shape
        w.annotate(None, SHEET, text, [])


@pytest.mark.parametrize("text", [
    "Seen on 13/01/2023 in Leeds.", "Date of issue: 13/01/2023", "The birth plan was signed on 13/01/2023.", "Né à Lyon, il a signé le 13/01/2023.",
    "Geburtsort Graz, Termin am 13.01.2023", "nato a Bari, residente dal 13/01/2023", "childbirth class on 13/01/2023",
])
def test_a_date_that_stands_after_no_birth_cue_is_kept(text):
    date = "13.01.2023" if "13.01.2023" in text else "13/01/2023"
    w.check_dates(SHEET, text, [span_of(text, date, "DATE")], [], [])
    w.check_dates(SHEET, text, [], w.date_spans(SHEET, text, []), [])


# The first lines of three chat exports of wide_pilot4 that the pass rejected in round 4 ("sheet date inside a longer time stamp"): the sheet
# gave the day of the chat as a DATE value, and the writer put it into the head of every message, before the clock time.
HEAD_STAMPS = {
    "de": ("09.01.2024", "[09.01.2024, 14:02] Swantje: hi, meine transfer hängt seit gestern, ETH is weg?? bitte hilfe\n"
                         "[09.01.2024, 14:03] Support: Hallo Swantje, wir schauen. Welche Adresse hast du genutzt?\n"
                         "[09.01.2024, 14:04] Swantje: meine ENS-Domain is swantje84.eth, da sollte es ankommen"),  # wide_pilot4-de-000037
    "fr": ("05-05-2022", "[05-05-2022 09:12] Marie-Luce: bonjour, mon transfert est bloqué depuis hier soir, 0.4 ETH, ça dit en attente\n"
                         "[05-05-2022 09:13] Support: Bonjour, ici Joanie du support. Je regarde ça avec vous.\n"
                         "[05-05-2022 09:14] Marie-Luce: merci Joanie, j'ai rien touché"),  # wide_pilot4-fr-000041
    "pt": ("12-03-2025", "[12-03-2025, 09:12] Fátima: Bom dia! Ainda tem a máquina de café disponível?\n"
                         "[12-03-2025, 09:15] Vendedor: Bom dia, sim ainda está à venda. Usei pouco, funciona na perfeição.\n"
                         "[12-03-2025, 09:16] Fátima: Boa. No anúncio pede 60 euros. Fica por 50?"),  # wide_pilot4-pt-000000
}


@pytest.mark.parametrize("lang", sorted(HEAD_STAMPS))
def test_a_date_of_the_sheet_inside_a_head_stamp_is_replaced_by_the_whole_stamp(lang, monkeypatch):
    """Round 4 rejected 3 of 360 documents of wide_pilot4 for this. Decision D37, step 2: the pass drops the sheet span and labels the whole
    stamp, so the head of every message of a chat has one TIMESTAMP span, as in a chat whose day is not on the sheet."""
    day, text = HEAD_STAMPS[lang]
    of_sheet = [Span(match.start(), match.end(), "DATE") for match in re.finditer(re.escape(day), text)]
    calls = answers(monkeypatch, {"candidates": [{"number": number, "class": "NONE"} for number in range(1, 4)], "spans": []}, NO_CHANGE)
    kinds(monkeypatch)
    lines = WideSheet(id="s1", lang=lang, country="DE", document_type="health_discharge_summary", writer="claude-haiku-5-5", words=50, date="2025-08-22",
                      topic="a chat", persons=[], values=[])
    result = w.annotate(None, lines, text, of_sheet)
    stamps = [line[1:line.index("]")] for line in text.split("\n")]
    assert len(of_sheet) == 3 and result.dropped == of_sheet  # the sheet spans, as the caller gave them
    assert strings(text, list(result.types)) == [("TIMESTAMP", stamp) for stamp in stamps]
    assert set(result.types.values()) == {"datetime_timestamp"}
    for stamp in stamps:  # the model sees the whole stamp as done, and no mark of the sheet day inside it
        assert f"[⟦DATE|{stamp}⟧]" in calls[0]["prompt"] and f"[⟦DATE|{stamp}⟧]" in calls[1]["prompt"]


def test_a_time_stamp_of_the_sheet_inside_a_longer_stamp_is_replaced_and_the_other_sheet_dates_stay(monkeypatch):
    """wide_pilot2-fr-000165: the sheet value "2026-02-11 21:52:52" stood in the line stamp "2026-02-11 21:52:52,114". 25 lines of the log had
    the whole stamp as one span and 5 had it without the milliseconds. Round 3 rejected the document; now every line has the whole stamp."""
    text = "2026-02-11 21:52:52,114 INFO  [anpr.match] plate read\n2026-02-11 21:52:53,018 INFO  [anpr.geo] done\nexport of 2026-02-11, next run 12/02/2026"
    stamp, day, other = span_of(text, "2026-02-11 21:52:52", "TIMESTAMP"), Span(text.rindex("2026-02-11"), text.rindex("2026-02-11") + 10, "DATE"), span_of(text, "12/02/2026", "DATE")
    answers(monkeypatch, {"candidates": [], "spans": []}, NO_CHANGE)
    kinds(monkeypatch)
    result = w.annotate(None, SHEET, text, [stamp, day, other])
    assert result.dropped == [stamp]  # a sheet date that is a whole date of the text stays a span of the sheet
    assert strings(text, list(result.types)) == [("TIMESTAMP", "2026-02-11 21:52:52,114"), ("TIMESTAMP", "2026-02-11 21:52:53,018")]
    assert w.replaced_dates(SHEET, text, [span_of(text, "2026-02-11 21:52:52,114", "TIMESTAMP")]) == []  # the whole stamp as the sheet value stays
    assert w.replaced_dates(SHEET, text, [span_of(text, "2026-02-11 21:52:52", "REFERENCE_NUMBER")]) == []  # only a span of the DATE family is replaced


def test_a_sheet_date_inside_a_stamp_that_code_cannot_label_rejects_the_document(monkeypatch):
    """The pass drops a sheet span only when it puts the whole stamp in its place. Another sheet value inside the same stamp keeps code from
    labelling the stamp: the document is rejected before a model call, as every such document was until round 4."""
    calls = answers(monkeypatch)
    text = "[09.01.2024, 14:02] Swantje: hi"
    with pytest.raises(Rejected, match="sheet date inside a time stamp that code cannot label: '09.01.2024, 14:02'") as problem:
        w.annotate(None, SHEET, text, [span_of(text, "09.01.2024", "DATE"), span_of(text, "14:02", "PIN_OR_CODE")])
    assert not isinstance(problem.value, w.NotPlaced) and not calls


@pytest.mark.parametrize("text, place, label", [
    ("Anna Keller, born in Leeds, lives in York.", "Leeds", "LOCATION"),
    ("Geburtsort: Kassel", "Kassel", "LOCATION"),
    ("née à Lille en 1984", "Lille", "LOCATION"),
    ("Lugar de nacimiento: Oaxaca", "Oaxaca", "REGION_OR_COUNTRY"),
    ("nato a Bari, residente a Torino", "Bari", "LOCATION"),
    ("Naturalidade: Braga", "Braga", "LOCATION"),
    ("geboren in Bayern", "Bayern", "REGION_OR_COUNTRY"),
])
def test_a_place_of_the_sheet_that_is_no_place_of_birth_right_after_a_birth_place_cue_rejects_the_document(text, place, label, monkeypatch):
    """Decision D37, step 3. The text makes the town a place of birth, and the class of the sheet span says another thing. PLACE_OF_BIRTH is
    masked by default and LOCATION is not, so the wrong label would teach the model to keep a birth place visible."""
    calls = answers(monkeypatch)
    with pytest.raises(Rejected, match=f"place of the sheet after a birth-place cue: .*{place}") as problem:
        w.annotate(None, SHEET, text, [span_of(text, place, label)])
    assert not isinstance(problem.value, w.NotPlaced) and not calls  # no model call was made
    w.check_birth_places(SHEET, text, [span_of(text, place, "PLACE_OF_BIRTH")])  # the class that the cue asks for
    w.check_birth_places(SHEET, text, [span_of(text, place, "ORGANIZATION")])  # only a place is checked


@pytest.mark.parametrize("text, place", [
    ("Anna Keller, born in Leeds, lives in York.", "York"), ("Geburtsort: Kassel\nWohnort: Graz", "Graz"), ("Born 1984. Office: Leeds", "Leeds"),
    ("ein Kunde aus Graz", "Graz"), ("nato a Bari, residente a Torino", "Torino"),
])
def test_a_place_of_the_sheet_that_stands_after_no_birth_place_cue_is_kept(text, place):
    w.check_birth_places(SHEET, text, [span_of(text, place, "LOCATION")])


def test_code_labels_the_dates_of_a_bank_message():
    """Decision D40 B3: the YYMMDD dates of the tags of an MT940 or MT103 message and of the records of a BAI2 file are DATE by a code rule.
    A string of six digits has no date shape, so until round 5 the model had to find each one."""
    mt940 = (":20:STMT260318\n:25:DE89370400440532013000\n:28C:00012/001\n:60F:C260317EUR1234,56\n:61:2603180318D250,00NTRFNONREF//B26031800017\n"
             ":86:SEPA LASTSCHRIFT 260101\n:62F:C260318EUR984,56\n:64:C260318EUR984,56\n:65:C260319EUR984,56")
    assert strings(mt940, w.date_spans(sheet(), mt940, [])) == [("DATE", value) for value in ("260317", "260318", "260318", "260318", "260319")]
    assert mt940[mt940.index("260317") - 6:mt940.index("260317")] == ":60F:C"
    mt103 = ":20:REF260317\n:23B:CRED\n:32A:260317EUR1234,56\n:33B:EUR1234,56\n:50K:/DE89370400440532013000"
    assert strings(mt103, w.date_spans(sheet(), mt103, [])) == [("DATE", "260317")]
    bai2 = "01,0004,12345,260317,1249,1,,,2/\n02,12345,0004,1,260316,2359,USD,2/\n03,0975312468,USD,010,500000,,,/\n16,165,1500000,V,260318,,REF260315/\n16,475,10000,0,260101,/\n49,2010000,4/"
    assert strings(bai2, w.date_spans(sheet(), bai2, [])) == [("DATE", "260317"), ("DATE", "260316"), ("DATE", "260318")]
    given = [span_of(mt103, "260317EUR", "REFERENCE_NUMBER")]
    assert w.date_spans(sheet(), mt103, given) == []  # a place that touches a given span is left out, as for every code date
    # fix round: one space or tab after the colon of the tag, as wide_r2_6k-fr-000180 writes it (":32A: 260317CHF1250,00")
    spaced = ":32A: 260317CHF1250,00\n:60F: C260317EUR1234,56\n:61: 2603180318D250,00NTRFNONREF\n:62F:\tC260319EUR984,56"
    assert strings(spaced, w.date_spans(sheet(), spaced, [])) == [("DATE", value) for value in ("260317", "260317", "260318", "260319")]
    assert "the date of six digits in a tag of a bank message (:60F:C⟦DATE|260317⟧EUR1234,56)" in w.SYSTEM  # the model sees these marks as done


def test_the_amount_after_the_date_of_a_bank_tag_is_a_candidate_with_its_currency_code():
    """Fix round of wave 2 (decision D40 B3). The amount stands glued to the date (':60F:C260317EUR1234,56'), so the amount regex gave no
    candidate and the model had to quote it. Now it is a candidate with fixed ends, as the stored MT103 documents have it ('CHF1250,00')."""
    message = (":20:STMT260318\n:60F:C260317EUR1234,56\n:61:2603180318D250,00NTRFNONREF//B26031800017\n:62F:C260318EUR984,56\n:64:C260318EUR984,\n"
               ":32A: 260317CHF1250,00\n:33B:CHF1250,00")
    dated = w.date_spans(sheet(), message, [])
    assert [value for _, value in strings(message, w.candidates(message, dated))] == ["EUR1234,56", "250,00", "EUR984,56", "EUR984,", "CHF1250,00", "CHF1250,00"]
    assert w.marked(message, [*dated, *w.candidates(message, dated)]).splitlines()[1] == ":60F:C⟦DATE|260317⟧⟦?1|EUR1234,56⟧"
    for text in ("see :60F:C260317EUR1234,56", ":60F:C261317EUR1234,56", ":28C:260317EUR1234,56", ":32A:260317EUR1234,5678", ":32A:260317eur12,00"):
        assert w.candidates(text, []) == [], text  # no tag at the start of the line, no date, another tag, no amount of the format


@pytest.mark.parametrize("line, amount", [
    (":61:2603180318D250,00NTRFNONREF//B26031800017", "250,00"), (":61:260318C1800,00NTRFGEHALT", "1800,00"), (":61: 2604020402D89,99NDDTNONREF//CARD0402", "89,99"),
    (":61:2603180318RC12,5NMSCNONREF", "12,5"), (":61:2603180318DR250,NCHK0042", "250,"), (":61:2603180318C1500,00S103REF", "1500,00"),
    (":61:2603180318D45,90FCHGNONREF", "45,90"),
])
def test_the_bare_amount_of_a_statement_line_of_a_bank_message_is_a_candidate(line, amount):
    """Lead decision B6: the amount of a ':61:' line is an AMOUNT, and the syntax writes it without a currency code, so the amount regex gave
    no candidate. It stands after the value date, the entry date, the debit or credit mark (also RC and RD) and the letter of the funds code,
    and before the transaction type."""
    dated = w.date_spans(sheet(), line, [])
    assert [value for _, value in strings(line, w.candidates(line, dated))] == [amount] and len(dated) == 1
    assert w.marked(line, [*dated, *w.candidates(line, dated)]).count("⟦?1|" + amount + "⟧") == 1


@pytest.mark.parametrize("text", [
    "see :61:2603180318D250,00NTRFNONREF", ":61:2613180318D250,00NTRFNONREF", ":61:2603180318D250NTRFNONREF", ":61:2603180318X250,00NTRFNONREF",
    ":61:2603180318D250,00", ":61:2603180318D250,00 NTRF", ":28C:2603180318D250,00NTRFNONREF", ":86:2603180318D250,00NTRFNONREF", ":61:2603180318D250,001NTRFNONREF",
])
def test_a_number_that_is_not_the_amount_of_a_statement_line_is_no_candidate(text):
    assert w.candidates(text, []) == []  # no tag at the start of the line, no date, no decimal comma, no debit or credit mark, no transaction type, another tag


def test_a_date_of_the_sheet_in_the_style_of_the_sheet_after_a_bank_tag_keeps_its_sheet_span():
    """wide_pilot4-pt-000020 writes ':32A:2022-01-30': a DATE value of the sheet in the date style of the sheet. BANK_DATE does not read that
    form; the span of the sheet is the label, and code adds no date and replaces none."""
    text = ":20:REF1\n:32A:2022-01-30\n:33B:EUR250,00"
    given = [span_of(text, "2022-01-30", "DATE")]
    assert w.date_spans(sheet(), text, given) == [] and w.replaced_dates(sheet(), text, given) == []


@pytest.mark.parametrize("text", [
    ":20:260317", ":28C:260317/001", ":60F:C261317EUR1234,56", ":60F:C260332EUR1234,56", ":32A:2603171EUR5", "see :60F:C260317EUR1,00", "ref 01,0004,12345,260317,1249",
    "01,0004,12345,261317,1249,1,,,2/", "16,165,1500000,S,260318,0,0/", ":61:26031D250,00", ":32A:  260317EUR5,00", ":32A:\n260317EUR5,00", ":60F: C 260317EUR1,00",
])
def test_code_labels_no_six_digits_of_a_bank_message_that_are_no_date_of_its_tag(text):
    assert w.date_spans(sheet(), text, []) == []


def test_code_labels_the_dates_of_an_edifact_message():
    """wide_pilot-en-000087: the stamp of the UNB header had no label, and the model labelled the DTM dates of one message only."""
    text = "UNB+UNOA:2+CARRIER+BORDER+251116:0930+000042'\nDTM+137:20251116:102'\nDTM+189:202511161430:203'\nDTM+329:760311'\nRFF+AVF:20251116'"
    assert strings(text, w.date_spans(sheet(), text, [])) == [("DATE", "251116:0930"), ("DATE", "20251116"), ("DATE", "202511161430")]
    born = SheetPerson(given="Anna", family="Keller", sex="F", birth="1976-03-11", role="the passenger")
    with_person = sheet()
    with_person.persons.append(born)
    assert w.date_spans(with_person, "DTM+329:19760311:102'", []) == []  # a birth date: the sheet labels it


@pytest.mark.parametrize("text, date", [
    ("DTM+36:310611'", "310611"), ("NAD+FL+++DOE:JOHN:WAYNE'\nDTM+182:210612'\nLOC+178+CDG'", "210612"), ("DOC+P:110:111+L8065620'DTM+36:150723'", "150723"),
    ("DTM+189:1303221615:201'", "1303221615"), ("TDT+20+AF006'LOC+125+CDG'DTM+189:2611240935:201'LOC+87+JFK'", "2611240935"),
])
def test_code_labels_the_dates_of_a_passenger_list_message(text, date):
    """Fix round of wave 3: the sheets now write the dates of a PAXLST message as the guide of WCO, IATA and ICAO does (six digits YYMMDD and no
    format code; the departure with its clock time and the format code 201), and no code rule read them: a date that the writer adds had a label
    only where the model quoted it."""
    assert strings(text, w.date_spans(sheet(), text, [])) == [("DATE", date)]


@pytest.mark.parametrize("text", [
    "DTM+329:640217'",  # the birth date of a passenger: a date of birth, which the sheet labels
    "DTM+36:311306'", "DTM+36:310632'", "DTM+36:3106110'", "DTM+36:31061'", "DTM+36:310611:102'", "DTM+36:310611", "XDTM+36:310611'", "RFF+36:310611'",
    "DTM+189:1303222615:201'", "DTM+189:1303221661:201'", "DTM+189:1303221615:203'", "DTM+189:1303221615'", "DTM+189:130322161500:201'",
])
def test_code_labels_no_birth_date_and_no_other_digits_of_a_dtm_segment(text):
    assert w.date_spans(sheet(), text, []) == []


def test_code_labels_the_date_column_of_a_statement():
    """wide_pilot-it-000005: 22 day/month dates in the rows of a bank statement had no label."""
    text = "ESTRATTO CONTO\n01/07 01/07 SALDO INIZIALE 2.100,00\n03/07 04/07 POS RIST. LA TORRETTA -46,80\n| 12/07 | BONIFICO | 150,00 |\nrata 1/3 del 15/07"
    assert strings(text, w.date_spans(sheet(), text, [])) == [("DATE", value) for value in ("01/07", "01/07", "03/07", "04/07", "12/07")]
    german = "03.04. Miete -900,00\n17.04. Gehalt 2.400,00\n28.04. Strom -80,00"
    assert strings(german, w.date_spans(sheet(), german, [])) == [("DATE", "03.04."), ("DATE", "17.04."), ("DATE", "28.04.")]


@pytest.mark.parametrize("text", [
    "12/03 PRLV SEPA EDF\n13/03 CB CARREFOUR",  # two rows are no column
    "01/12 150,00\n02/12 150,00\n03/12 150,00",  # instalment 1, 2, 3 of 12
    "1/2 cup flour\n1/4 cup sugar\n3/4 cup milk",  # fractions
    "12/03/2024-A ok\n13/03/2024-B ok\n14/03/2024-C ok",  # ids that start like a date
    "see 12/03 here\nsee 13/03 here\nsee 14/03 here",  # not at the start of the row
])
def test_code_labels_no_column_that_is_no_date_column(text):
    assert w.date_spans(sheet(), text, []) == []


def test_code_leaves_a_full_date_to_the_model_when_it_can_be_a_birth_date_or_a_version():
    born = SheetPerson(given="Anna", family="Keller", sex="F", birth="1976-03-11", role="the patient")
    with_person = WideSheet(id="s1", lang="en", country="GB", document_type="health_discharge_summary", writer="claude-haiku-5-5", words=50,
                            date="2025-08-22", topic="a visit", persons=[born], values=[])
    text = "DOB 11/03/1976 or 03-11-1976 or 1976-03-11, seen 12/03/2024\n\"api_version\": \"2022-11-15\", updated 2022-11-16\n1976-03-11 09:14:07 born"
    assert strings(text, w.date_spans(with_person, text, [])) == [("DATE", "12/03/2024"), ("DATE", "2022-11-16"), ("DATE", "1976-03-11 09:14:07")]
    assert [text[span.start:span.end] for span in w.candidates(text, w.date_spans(with_person, text, []))] == ["11/03/1976", "03-11-1976", "1976-03-11", "2022-11-15"]


def test_code_puts_no_date_on_a_given_span_or_on_a_lookalike_of_the_sheet():
    text = "Ticket 2024-03-12 09:14:07 opened 2024-03-12 09:15:00\nTemplate 20220227101500 printed 13/03/2024"
    given = [span_of(text, "2024-03-12 09:14:07", "REFERENCE_NUMBER")]
    blocked, dated = w.code_marks(sheet(lookalike("V1", "20220227101500")), text, given)
    assert strings(text, blocked) == [("NONE", "20220227101500")]
    assert strings(text, dated) == [("DATE", "2024-03-12 09:15:00"), ("DATE", "13/03/2024")]


def test_candidates_are_numbered_in_reading_order_and_leave_the_given_spans_out():
    text = "Born 03-11-1936. Paid EUR 35.00 on 22 August 2025, again on 22 August 2025."
    given = [span_of(text, "03-11-1936", "DATE_OF_BIRTH")]
    assert strings(text, w.candidates(text, given)) == [("?1", "EUR 35.00"), ("?2", "22 August 2025"), ("?3", "22 August 2025")]


# ---- marks and quotes ---------------------------------------------------------------------------------

def test_marked_shows_given_spans_and_candidates_and_unmarked_gives_the_text_back():
    text = "Anna Keller paid EUR 35.00 on 22 August 2025."
    given = [span_of(text, "Anna Keller", "PERSON_NAME")]
    shown = w.marked(text, [*given, *w.candidates(text, given)])
    assert shown == "⟦PERSON_NAME|Anna Keller⟧ paid ⟦?1|EUR 35.00⟧ on ⟦?2|22 August 2025⟧."
    assert w.unmarked(shown) == text


def test_unmarked_removes_the_marks_of_the_review_step_too():
    shown = "⟦PERSON_NAME|Anna Keller⟧, ⟦1:OCCUPATION|nurse⟧, code ⟦NONE|11-03-1976⟧, has ⟦12:HEALTH|asthma⟧."
    assert w.unmarked(shown) == "Anna Keller, nurse, code 11-03-1976, has asthma."


def test_marked_refuses_overlapping_spans():
    with pytest.raises(ValueError, match="overlaps"):
        w.marked("Anna Keller", [Span(0, 11, "PERSON_NAME"), Span(5, 11, "PERSON_NAME")])


def test_a_quote_is_placed_by_its_context():
    text = "Her mother had diabetes. A leaflet about diabetes lay on the table."
    spans, problems = w.place_quotes([{"class": "HEALTH", "quote": "diabetes", "context": "mother had diabetes."}], text)
    assert spans == [Span(15, 23, "HEALTH")] and problems == []


def test_a_context_that_stands_at_two_places_gives_two_spans():
    text = "status=ok site=Lyon\nstatus=ok site=Lyon\nstatus=ok site=Paris"
    spans, problems = w.place_quotes([{"class": "LOCATION", "quote": "Lyon", "context": "site=Lyon"}], text)
    assert strings(text, spans) == [("LOCATION", "Lyon"), ("LOCATION", "Lyon")] and [span.start for span in spans] == [15, 35] and problems == []


def test_marks_in_a_quote_or_a_context_are_removed():
    text = "Anna Keller works as a nurse since 3 May 2024."
    entry = {"class": "OCCUPATION", "quote": "nurse", "context": "⟦PERSON_NAME|Anna Keller⟧ works as a nurse since ⟦?1|3 May 2024⟧"}
    spans, problems = w.place_quotes([entry], text)
    assert strings(text, spans) == [("OCCUPATION", "nurse")] and problems == []


def test_half_a_mark_at_the_end_of_a_context_is_removed():
    """The model sometimes starts or ends a context inside a marked value."""
    text = "Luz Anda, de 24 años, fue contactada el 3 de mayo."
    entries = [{"class": "AGE", "quote": "24 años", "context": "Anda⟧, de 24 años, fue contactada"}, {"class": "DATE", "quote": "3 de mayo", "context": "contactada el ⟦?1|3 de"}]
    spans, problems = w.place_quotes(entries[:1], text)
    assert strings(text, spans) == [("AGE", "24 años")] and problems == []
    assert w.unmarked(entries[1]["context"]) == "contactada el 3 de"


def test_a_short_quote_is_placed_between_word_boundaries():
    """'w' stands three times in its context, once as a word."""
    text = "Patientin, 88 J., w, kommt wegen Husten."
    spans, problems = w.place_quotes([{"class": "GENDER", "quote": "w", "context": "88 J., w, kommt wegen"}], text)
    assert [(span.start, span.end) for span in spans] == [(18, 19)] and problems == []


def test_a_quote_at_two_places_of_its_context_gives_two_spans_and_another_case_is_found():
    text = "Puebla, Puebla, a 27 de noviembre de 2024. Physio à domicile trois fois par semaine."
    entries = [{"class": "LOCATION", "quote": "Puebla", "context": "Puebla, Puebla, a 27 de noviembre"},
               {"class": "HEALTH", "quote": "physio à domicile", "context": "Physio à domicile trois fois"}]
    spans, problems = w.place_quotes(entries, text)
    assert strings(text, spans) == [("LOCATION", "Puebla"), ("LOCATION", "Puebla"), ("HEALTH", "Physio à domicile")] and problems == []


@pytest.mark.parametrize("family, quote, text", [
    ("ORGANIZATION", "TP", "Voo / Flight TP1694 FNC-LIS"),  # wide_pilot5: the first letters of a flight number became an ORGANIZATION span
    ("LOCATION", "Graz", "Abfahrt Grazer Hauptbahnhof 08:12"),
    ("LOCATION", "Lyon", "ligne LYONNAISE 12"),  # the quote in another case, inside a word
    ("ORGANIZATION", "SNCF", "billet eSNCF2 du jour"),
])
def test_a_name_quote_inside_a_word_or_a_number_is_not_placed(family, quote, text):
    """Batch 5, item S4. A quote that stood once in its context was placed with no boundary test: 1 of 806 ORGANIZATION spans of the model in
    the accepted documents of pilot 5 cut a token ('TP' in 'TP1694'). A name is a word of its own."""
    spans, problems = w.place_quotes([{"class": family, "quote": quote, "context": text}], text)
    assert spans == [] and len(problems) == 1 and f"{family} quote {quote!r}" in problems[0]


def test_a_name_quote_between_word_boundaries_is_placed_and_the_other_families_keep_a_quote_inside_a_token():
    text = "Voo TP1694 FNC-LIS, operado pela TP. Passageira 75F, 46-jährig, site=lyon."
    entries = [{"class": "ORGANIZATION", "quote": "TP", "context": "Voo TP1694 FNC-LIS, operado pela TP."},  # twice in its context, once as a word
               {"class": "LOCATION", "quote": "FNC", "context": "TP1694 FNC-LIS"},  # a hyphen is a boundary
               {"class": "LOCATION", "quote": "Lyon", "context": "site=lyon."},  # another case, between boundaries
               {"class": "GENDER", "quote": "F", "context": "Passageira 75F"},  # right spans of pilot 5 that cut a token: the rule is for names only
               {"class": "AGE", "quote": "46", "context": "46-jährig"}]
    spans, problems = w.place_quotes(entries, text)
    assert problems == []
    assert [(span.label, text[span.start:span.end], span.start) for span in spans] == [
        ("ORGANIZATION", "TP", text.index("TP.")), ("LOCATION", "FNC", text.index("FNC")), ("LOCATION", "lyon", text.index("lyon")),
        ("GENDER", "F", text.index("75F") + 2), ("AGE", "46", text.index("46"))]


def test_an_answer_with_a_name_quote_inside_a_flight_number_is_asked_again_and_then_rejected(monkeypatch):
    text = "Voo / Flight TP1694 FNC-LIS"
    answer = {"candidates": [], "spans": [{"class": "ORGANIZATION", "quote": "TP", "context": "Flight TP1694 FNC-LIS"}]}
    prompts = []

    def ask(client, prompt, schema, effort, max_tokens):
        prompts.append(prompt)
        return answer, {"input_tokens": 1, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, "output_tokens": 1}

    monkeypatch.setattr(w, "ask", ask)
    with pytest.raises(w.NotPlaced, match="ORGANIZATION quote 'TP'"):
        w.first_step(None, "head", text, [], [])
    assert len(prompts) == 2 and "An earlier answer was not usable: ORGANIZATION quote 'TP'" in prompts[1]


FLIGHT = "Voo / Flight TP1694 FNC-LIS\nOperado por TAP Air Portugal.\n"


@pytest.mark.parametrize("family, quote, context", [
    ("ORGANIZATION", "TP", "Flight TP"),  # the context ends at the quote: the next character of the text is "1"
    ("ORGANIZATION", "TP", "TP"),  # the context is the quote
    ("ORGANIZATION", "TP", "TP16"),  # the context ends inside the token
    ("ORGANIZATION", "AP", "AP Air Portugal"),  # the context starts at the quote: the character before it in the text is "T"
    ("LOCATION", "Port", "por TAP Air Port"),  # the quote in "Portugal"
])
def test_a_name_quote_at_the_end_of_its_context_is_tested_against_the_characters_of_the_text(family, quote, context):
    """Batch 5, item S4, fix round 1. The boundary test ran inside the context string, so the first and the last character of the context counted as
    a boundary: a second answer with a shorter context ('Flight TP') placed the quote inside 'TP1694'."""
    spans, problems = w.place_quotes([{"class": family, "quote": quote, "context": context}], FLIGHT)
    assert spans == [] and len(problems) == 1 and f"{family} quote {quote!r}" in problems[0]


def test_a_name_quote_at_the_end_of_its_context_is_placed_where_the_text_has_a_boundary_there():
    entries = [{"class": "ORGANIZATION", "quote": "TAP", "context": "por TAP"},  # the context ends at the quote, and a space follows in the text
               {"class": "ORGANIZATION", "quote": "TAP Air Portugal", "context": "TAP Air Portugal"},  # the context is the quote
               {"class": "LOCATION", "quote": "LIS", "context": "LIS"},  # a hyphen before it and a line break after it
               {"class": "LOCATION", "quote": "FNC", "context": "FNC"},
               {"class": "GENDER", "quote": "F", "context": "F"}]  # another family keeps its rule: "F" of "Flight" and of "FNC" (two places of the context)
    spans, problems = w.place_quotes(entries, FLIGHT)
    assert problems == []
    assert [(span.label, FLIGHT[span.start:span.end], span.start) for span in spans] == [
        ("ORGANIZATION", "TAP", FLIGHT.index("TAP")), ("ORGANIZATION", "TAP Air Portugal", FLIGHT.index("TAP")), ("LOCATION", "LIS", FLIGHT.index("LIS")),
        ("LOCATION", "FNC", FLIGHT.index("FNC")), ("GENDER", "F", FLIGHT.index("Flight")), ("GENDER", "F", FLIGHT.index("FNC"))]


def test_a_name_context_that_stands_twice_in_the_text_places_the_quote_only_where_it_is_a_word_of_its_own():
    text = "Voo TP1694 FNC-LIS, operado pela TP."
    spans, problems = w.place_quotes([{"class": "ORGANIZATION", "quote": "TP", "context": "TP"}], text)
    assert [(span.start, span.end) for span in spans] == [(text.index("TP."), text.index("TP.") + 2)] and problems == []


def test_a_second_answer_with_a_shorter_context_does_not_place_a_name_quote_inside_a_flight_number(monkeypatch):
    answers = [{"candidates": [], "spans": [{"class": "ORGANIZATION", "quote": "TP", "context": context}]} for context in ("Flight TP1694 FNC-LIS", "Flight TP")]
    prompts = []

    def ask(client, prompt, schema, effort, max_tokens):
        prompts.append(prompt)
        return answers[len(prompts) - 1], {"input_tokens": 1, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, "output_tokens": 1}

    monkeypatch.setattr(w, "ask", ask)
    with pytest.raises(w.NotPlaced, match="ORGANIZATION quote 'TP' in context 'Flight TP'"):
        w.first_step(None, "head", FLIGHT, [], [])
    assert len(prompts) == 2


@pytest.mark.parametrize("entry", [
    {"class": "HEALTH", "quote": "asthma", "context": "has asthma"},  # the context is not in the text
    {"class": "HEALTH", "quote": "diabetes", "context": "had diabètes"},  # the context was changed
    {"class": "HEALTH", "quote": "diabetes", "context": "diabetes. A leaflet about diabetes"},  # a sensitive term stands twice in its context
    {"class": "HEALTH", "quote": "", "context": "mother had diabetes"},  # no quote
    {"class": "HEALTH", "quote": "asthma", "context": "mother had diabetes"},  # the quote is not in its context
])
def test_an_entry_without_a_place_is_a_problem(entry):
    spans, problems = w.place_quotes([entry], "Her mother had diabetes. A leaflet about diabetes lay on the table.")
    assert spans == [] and len(problems) == 1 and "HEALTH" in problems[0]


RADIOLOGY = "FINDINGS: No focal consolidation, no pleural  effusion, no pneumothorax.\nIMPRESSION: No pleural effusion.\nNo fever"


def test_a_context_in_another_case_is_placed():
    """wide_pilot4-en-000041 (1 of 32 rejects): the text has "No focal consolidation, no pleural effusion", the model wrote the context
    with a small "n". The quote stands twice in the text, so only the context places it."""
    text = RADIOLOGY.replace("  ", " ")
    entry = {"class": "HEALTH", "quote": "pleural effusion", "context": "no focal consolidation, no pleural effusion, no pneumothorax."}
    spans, problems = w.place_quotes([entry], text)
    assert spans == [span_of(text, "pleural effusion", "HEALTH")] and problems == []
    spans, problems = w.place_quotes([{**entry, "quote": "Focal consolidation"}], text)  # the quote too stands as the text has it
    assert strings(text, spans) == [("HEALTH", "focal consolidation")] and problems == []


def test_a_context_with_other_runs_of_spaces_is_placed():
    one_space = {"class": "HEALTH", "quote": "pneumothorax", "context": "no pleural effusion, no pneumothorax."}  # the text has two spaces
    two_spaces = {"class": "HEALTH", "quote": "pneumothorax", "context": "effusion,  no \tpneumothorax."}  # the text has one
    for entry in (one_space, two_spaces):
        spans, problems = w.place_quotes([entry], RADIOLOGY)
        assert spans == [span_of(RADIOLOGY, "pneumothorax", "HEALTH")] and problems == [], entry


def test_the_exact_place_of_a_context_goes_before_a_place_in_another_case():
    text = "Site: lyon (test)\nsite: Lyon (prod)\nSITE:  LYON (old)"
    spans, problems = w.place_quotes([{"class": "LOCATION", "quote": "Lyon", "context": "site: Lyon (prod)"}], text)
    assert [span.start for span in spans] == [text.index("Lyon")] and problems == []  # one span: the other lines are not searched
    spans, problems = w.place_quotes([{"class": "LOCATION", "quote": "Lyon", "context": "SITE: Lyon"}], text)  # no exact place: every line
    assert strings(text, spans) == [("LOCATION", "lyon"), ("LOCATION", "Lyon"), ("LOCATION", "LYON")] and problems == []


@pytest.mark.parametrize("context", [
    "no pneumothorax. IMPRESSION: No pleural effusion.",  # a space where the text has a line break
    "no pneumothorax.\n impression: No pleural effusion.",  # a line break is matched as it is, and no space follows it in the text
    "No pleural effusion. No fever",
    "no pleuraleffusion, no pneumothorax",  # a space of the text is missing
])
def test_a_context_over_a_line_break_or_without_a_space_of_the_text_is_still_a_problem(context):
    spans, problems = w.place_quotes([{"class": "HEALTH", "quote": "pleural effusion", "context": context}], RADIOLOGY)
    assert spans == [] and len(problems) == 1


def test_decided_keeps_the_candidates_with_a_class_and_reports_the_ones_without_a_decision():
    text = "Paid EUR 35.00 on 22 August 2025, version 8.10.39."
    proposed = w.candidates(text, [])
    assert [span.label for span in proposed] == ["?1", "?2", "?3"]
    decisions = [{"number": 1, "class": "AMOUNT"}, {"number": 2, "class": "DATE"}, {"number": 3, "class": "NONE"}]
    spans, problems = w.decided(decisions, proposed)
    assert strings(text, spans) == [("AMOUNT", "EUR 35.00"), ("DATE", "22 August 2025")] and problems == []
    spans, problems = w.decided(decisions[:1], proposed)
    assert strings(text, spans) == [("AMOUNT", "EUR 35.00")] and problems == ["no decision for the candidates ?2, ?3"]


# ---- span rules -----------------------------------------------------------------------------------------

def test_tidy_removes_white_space_at_the_ends():
    text = "has  type 2 diabetes \t and"
    assert strings(text, w.tidy(text, Span(3, 22, "HEALTH"))) == [("HEALTH", "type 2 diabetes")]
    assert w.tidy(text, Span(3, 5, "HEALTH")) == []  # white space only


def test_tidy_cuts_a_span_at_line_breaks():
    text = "Diagnosen: Lumbale Myalgie \r\n  Kontaktdermatitis\n\nEnde"
    pieces = w.tidy(text, Span(11, len(text) - 4, "HEALTH"))
    assert strings(text, pieces) == [("HEALTH", "Lumbale Myalgie"), ("HEALTH", "Kontaktdermatitis")]
    assert all("\n" not in text[piece.start:piece.end] for piece in pieces)


def test_a_found_span_that_touches_a_given_span_is_dropped():
    text = "Clinique Anna Keller, Lyon"
    given = [span_of(text, "Anna Keller", "PERSON_NAME")]
    found = [Span(0, 20, "ORGANIZATION"), span_of(text, "Lyon", "LOCATION")]
    assert w.without_overlaps(found, given) == [span_of(text, "Lyon", "LOCATION")]


def test_a_sensitive_class_wins_over_a_context_class_then_the_longer_span_wins():
    text = "afiliado al PSOE de Madrid desde 2019"
    party = span_of(text, "PSOE", "POLITICAL_OR_UNION")
    assert w.without_overlaps([span_of(text, "PSOE de Madrid", "ORGANIZATION"), party], []) == [party]  # also when the context span is longer
    assert w.without_overlaps([span_of(text, "PSOE", "ORGANIZATION"), party], []) == [party]
    town, long_town = span_of(text, "Madrid", "LOCATION"), span_of(text, "de Madrid", "LOCATION")
    assert w.without_overlaps([town, long_town, town], []) == [long_town]
    assert w.without_overlaps([party, town, span_of(text, "2019", "DATE")], []) == [party, town, span_of(text, "2019", "DATE")]


# ---- look-alikes of the sheet ---------------------------------------------------------------------------------

def lookalike(key: str, text: str) -> SheetValue:
    return SheetValue(key=key, entity_type="date_of_birth_numeric", name="stock location code", text=text, pieces=[], match="every_occurrence", format="")


def sheet(*values: SheetValue) -> WideSheet:
    return WideSheet(id="s1", lang="en", country="GB", document_type="health_discharge_summary", writer="claude-haiku-5-5", words=50, date="2025-08-22",
                     topic="a visit", persons=[], values=list(values))


def test_a_lookalike_with_the_shape_of_a_date_or_an_amount_is_a_no_label_span():
    text = "Stock location code: 11-03-1976\nPrice list no. EUR 250.00, 3865 pieces, booked 4 h 34 min\nSeen on 11 March 1976."
    values = [lookalike("V1", "11-03-1976"), lookalike("V2", "EUR 250.00"), lookalike("V3", "3865"), lookalike("V4", "4 h 34 min")]
    assert strings(text, w.no_label_spans(sheet(*values), text, [])) == [("NONE", "11-03-1976"), ("NONE", "EUR 250.00")]
    assert w.no_label_spans(sheet(), text, []) == []  # the same strings are no look-alikes of this sheet
    given = [span_of(text, "code: 11-03-1976", "REFERENCE_NUMBER")]
    assert strings(text, w.no_label_spans(sheet(*values), text, given)) == [("NONE", "EUR 250.00")]  # a place inside a given span is left out


# ---- the two steps with a model that is not called -----------------------------------------------------------

TEXT = "Anna Keller, nurse, paid EUR 35.00 on 22 August 2025.\nShe has asthma."
GIVEN = [Span(0, 11, "PERSON_NAME")]
GOOD = {
    "candidates": [{"number": 1, "class": "AMOUNT"}, {"number": 2, "class": "DATE"}],
    "spans": [{"class": "OCCUPATION", "quote": "nurse", "context": "Keller, nurse, paid"}, {"class": "HEALTH", "quote": "asthma", "context": "She has asthma."},
              {"class": "ORGANIZATION", "quote": "Anna Keller", "context": "Anna Keller, nurse"}],
}
BAD = {"candidates": [{"number": 1, "class": "AMOUNT"}], "spans": [{"class": "HEALTH", "quote": "asthma", "context": "she had asthma"}]}
NO_CHANGE = {"wrong": [], "missed": []}
USAGE = {"input_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 9000, "output_tokens": 40}
SHEET = sheet()
FOUND = [span_of(TEXT, "nurse", "OCCUPATION"), span_of(TEXT, "EUR 35.00", "AMOUNT"), span_of(TEXT, "22 August 2025", "DATE"), span_of(TEXT, "asthma", "HEALTH")]
HEAD = "Language: English\nKind of document: Hospital discharge summary"


def wrong(number: int, rule: str = "no person has the fact") -> dict:
    """One entry of the "wrong" list of a review answer."""
    return {"number": number, "rule": rule}


def answers(monkeypatch, *replies: dict | None) -> list[dict]:
    """Make w.ask give these replies in turn; a reply that is an exception is raised, as ask does for a refusal. Return the list that
    collects the calls (prompt, schema, effort, max_tokens)."""
    calls: list[dict] = []
    queue = list(replies)

    def ask(client, prompt, schema, effort, max_tokens):
        calls.append({"prompt": prompt, "schema": schema, "effort": effort, "max_tokens": max_tokens})
        reply = queue.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply, dict(USAGE)

    monkeypatch.setattr(w, "ask", ask)
    return calls


def generic_type(family: str) -> str:
    """A type of the family for the stand-in of the kind call: the first entity type of its first class."""
    return taxonomy.entity_types_of(w.MEMBERS[family][0])[0].id


def kinds(monkeypatch, named: dict[str, str] | None = None) -> list[dict]:
    """Stand-ins for the two functions of the kind step, so the tests need no network and not the rules of wide_kinds. Code types a date (a
    time stamp when it holds a clock time) and an amount. The kind call gives each other span the type that `named` has for its text, else
    generic_type. Return the list that collects the kind calls (head, marks, spans)."""
    calls: list[dict] = []

    def code_kind(text, span, layout):
        if span.label == "DATE":
            return "datetime_timestamp" if ":" in text[span.start:span.end] else "date_event"
        return "monetary_amount" if span.label == "AMOUNT" else None

    def model_kinds(client, head, text, marks, spans):
        calls.append({"head": head, "marks": marks, "spans": spans})
        return {span: (named or {}).get(text[span.start:span.end], generic_type(span.label)) for span in spans}, Counter(USAGE, calls=1)

    monkeypatch.setattr(w.wide_kinds, "code_kind", code_kind)
    monkeypatch.setattr(w.wide_kind_model, "model_kinds", model_kinds)
    return calls


def test_the_first_step_returns_the_new_spans(monkeypatch):
    calls = answers(monkeypatch, GOOD)
    spans, usage = w.first_step(None, HEAD, TEXT, GIVEN, [])
    assert spans == FOUND and usage == {**USAGE, "calls": 1}  # no span on the given name
    assert calls[0]["schema"] is w.SCHEMA and calls[0]["effort"] == w.FIRST_EFFORT
    assert calls[0]["prompt"] == f"{HEAD}\n\nDOCUMENT\n⟦PERSON_NAME|Anna Keller⟧, nurse, paid ⟦?1|EUR 35.00⟧ on ⟦?2|22 August 2025⟧.\nShe has asthma."


def test_the_first_step_asks_once_more_with_the_reason(monkeypatch):
    calls = answers(monkeypatch, BAD, GOOD)
    spans, usage = w.first_step(None, HEAD, TEXT, GIVEN, [])
    assert spans == FOUND and usage["calls"] == 2 and usage["output_tokens"] == 80
    assert "An earlier answer was not usable" not in calls[0]["prompt"]
    assert "HEALTH quote 'asthma' in context 'she had asthma'; no decision for the candidates ?2" in calls[1]["prompt"]


def test_the_first_step_fails_after_two_answers_without_a_place(monkeypatch):
    answers(monkeypatch, BAD, BAD)
    with pytest.raises(w.NotPlaced, match="annotation not placed: HEALTH quote 'asthma'") as problem:
        w.first_step(None, HEAD, TEXT, GIVEN, [])
    assert problem.value.usage["calls"] == 2  # the tokens of both calls go to the manifest


def test_an_answer_that_stopped_at_the_token_limit_is_asked_again(monkeypatch):
    calls = answers(monkeypatch, None, GOOD)
    spans, usage = w.first_step(None, HEAD, TEXT, GIVEN, [])
    assert spans == FOUND and usage["calls"] == 2
    assert f"An earlier answer was not usable: {w.CUT_OFF}. Answer again in full." in calls[1]["prompt"]
    answers(monkeypatch, None, None)
    with pytest.raises(w.NotPlaced, match="annotation not placed: the answer stopped at the token limit"):
        w.first_step(None, HEAD, TEXT, GIVEN, [])
    answers(monkeypatch, None, None)
    with pytest.raises(w.NotPlaced, match="review not placed: the answer stopped at the token limit"):
        w.review(None, HEAD, TEXT, GIVEN, FOUND, [])


def test_the_review_shows_the_first_step_spans_with_numbers_and_keeps_them_when_nothing_is_wrong(monkeypatch):
    calls = answers(monkeypatch, NO_CHANGE)
    spans, usage = w.review(None, HEAD, TEXT, GIVEN, FOUND, [])
    assert spans == FOUND and usage == {**USAGE, "calls": 1}
    assert calls[0]["schema"] is w.REVIEW_SCHEMA and calls[0]["effort"] == w.REVIEW_EFFORT
    assert calls[0]["prompt"] == (f"{w.REVIEW_HEAD}\n{HEAD}\n\nDOCUMENT\n⟦PERSON_NAME|Anna Keller⟧, ⟦1:OCCUPATION|nurse⟧, paid ⟦2:AMOUNT|EUR 35.00⟧ on "
                                  "⟦3:DATE|22 August 2025⟧.\nShe has ⟦4:HEALTH|asthma⟧.")


def test_the_review_drops_a_wrong_span_and_adds_a_missed_one(monkeypatch):
    text = "Anna Keller works in finance at Keller Logistik GmbH in Graz."
    given = [span_of(text, "Anna Keller", "PERSON_NAME")]
    found = [span_of(text, "works in finance", "OCCUPATION"), span_of(text, "Keller Logistik GmbH", "ORGANIZATION")]
    answers(monkeypatch, {"wrong": [wrong(1, "a verb or a cue word inside the span")], "missed": [{"class": "LOCATION", "quote": "Graz", "context": "GmbH in Graz."}]})
    spans, _ = w.review(None, HEAD, text, given, found, [])
    assert strings(text, spans) == [("ORGANIZATION", "Keller Logistik GmbH"), ("LOCATION", "Graz")]


def test_the_review_must_name_the_rule_that_a_wrong_span_breaks():
    """Asked for numbers alone, the review dropped the right DATE '27 aprile 2022' of wide_pilot-it-000003 in 3 of 3 answers, without thinking."""
    entry = w.REVIEW_SCHEMA["properties"]["wrong"]["items"]
    assert entry["required"] == ["number", "rule"] and entry["properties"]["rule"]["enum"] == list(w.WRONG_RULES)
    assert "each with its number and with the one rule that it breaks: " + "; ".join(w.WRONG_RULES) + ". A span that breaks none of these rules stays" in w.SYSTEM
    assert not any("date" in rule or "twice" in rule for rule in w.WRONG_RULES)  # no rule lets a date go because it stands twice


def test_a_span_of_the_review_wins_over_a_first_step_span_that_it_touches(monkeypatch):
    """The review corrects the ends or the class of a span without naming the old span as wrong."""
    text = "The traveller, aged 85, left from Dublin Port."
    found = [span_of(text, "aged 85", "AGE"), span_of(text, "Dublin Port", "ORGANIZATION")]
    missed = [{"class": "AGE", "quote": "85", "context": "aged 85, left"}, {"class": "LOCATION", "quote": "Dublin Port", "context": "from Dublin Port."},
              {"class": "ORGANIZATION", "quote": "The traveller", "context": "The traveller, aged"}]
    answers(monkeypatch, {"wrong": [], "missed": missed})
    spans, _ = w.review(None, HEAD, text, [span_of(text, "The traveller", "PERSON_NAME")], found, [])
    assert strings(text, spans) == [("AGE", "85"), ("LOCATION", "Dublin Port")]  # and no span on the given name


def test_the_review_asks_once_more_for_a_number_that_no_span_has_and_then_fails(monkeypatch):
    calls = answers(monkeypatch, {"wrong": [wrong(0), wrong(9)], "missed": []}, {"wrong": [wrong(4)], "missed": []})
    spans, usage = w.review(None, HEAD, TEXT, GIVEN, FOUND, [])
    assert spans == FOUND[:3] and usage["calls"] == 2
    assert "An earlier answer was not usable: no first-step span has the numbers 0, 9. Answer again in full." in calls[1]["prompt"]
    unplaced = {"wrong": [], "missed": [{"class": "HEALTH", "quote": "asthma", "context": "she had asthma"}]}
    answers(monkeypatch, unplaced, unplaced)
    with pytest.raises(w.NotPlaced, match="review not placed: HEALTH quote 'asthma'") as problem:
        w.review(None, HEAD, TEXT, GIVEN, FOUND, [])
    assert problem.value.usage["calls"] == 2


BODY = "Stadtspital Ittigen\nAufnahme: Frau Keller aus Bern, wohnhaft in Ittigen, Termin im Spital"
PLACES = [Span(match.start(), match.end(), "LOCATION") for match in re.finditer("Ittigen", BODY)]  # the town of the sheet at both places
BODY_NAME = {"class": "ORGANIZATION", "quote": "Stadtspital Ittigen", "context": "Stadtspital Ittigen"}


def test_an_organisation_over_a_place_of_the_sheet_rejects_the_document(monkeypatch):
    """wide_pilot2-de-000138 "Stadtspital Ittigen", pt-000092 "Centro de Estudos Clínicos de Melgaço", pt-000147 "PSP - Comando Territorial de
    Évora" (9 of 1,103 documents by a narrow regex): the town of the sheet kept its LOCATION label inside the name of a body, and the
    ORGANIZATION span of the model was dropped because it touched a given span."""
    assert [BODY[span.start:span.end] for span in PLACES] == ["Ittigen", "Ittigen"]
    assert f"Stadtspital {w.OPEN}LOCATION|Ittigen{w.CLOSE}" in w.SYSTEM and "report the whole name as one ORGANIZATION span" in w.SYSTEM
    answers(monkeypatch, {"candidates": [], "spans": [BODY_NAME, {"class": "LOCATION", "quote": "Bern", "context": "aus Bern, wohnhaft"}]})
    with pytest.raises(w.PlaceInName, match="place of the sheet inside the name of an organisation: Stadtspital Ittigen") as problem:
        w.first_step(None, HEAD, BODY, PLACES, [])
    assert isinstance(problem.value, Rejected) and problem.value.usage == {**USAGE, "calls": 1}
    answers(monkeypatch, {"wrong": [], "missed": [BODY_NAME]})
    with pytest.raises(w.PlaceInName, match="Stadtspital Ittigen") as problem:
        w.review(None, HEAD, BODY, PLACES, [], [])
    assert problem.value.usage["calls"] == 1


def test_a_span_that_only_touches_a_place_of_the_sheet_is_dropped_as_before(monkeypatch):
    on_place = {"class": "ORGANIZATION", "quote": "Ittigen", "context": "wohnhaft in Ittigen, Termin"}  # the same ends as the place: no name around it
    other_class = {"class": "LOCATION", "quote": "Stadtspital Ittigen", "context": "Stadtspital Ittigen"}  # only an ORGANIZATION shows a body
    over_a_name = {"class": "ORGANIZATION", "quote": "Frau Keller aus Bern", "context": "Aufnahme: Frau Keller aus Bern"}  # no LOCATION of the sheet inside
    answers(monkeypatch, {"candidates": [], "spans": [on_place, other_class, over_a_name]})
    spans, _ = w.first_step(None, HEAD, BODY, [*PLACES, span_of(BODY, "Keller", "PERSON_NAME")], [])
    assert spans == []


# ---- the HEALTH recall step of a dense clinical text (decision D29) -------------------------------------------

DENSE = ("Befund: Asthma, Fieber, Husten, Schwindel, Übelkeit, Ekzem, Migräne und Gicht.\n"
         "Herz: keine Ödeme. Puls: 68/min.\n"
         "Empfehlung: Kontrolle wegen des Asthma. Bei Fieber sofort melden.")
TERMS = ("Asthma", "Fieber", "Husten", "Schwindel", "Übelkeit", "Ekzem", "Migräne", "Gicht")
DENSE_FOUND = [span_of(DENSE, term, "HEALTH") for term in TERMS]
RECALL = {
    "candidates": [{"number": 1, "class": "HEALTH"}, {"number": 2, "class": "NONE"}],
    "missed": [{"class": "HEALTH", "kind": "a finding that the text denies or excludes", "quote": "Ödeme", "context": "keine Ödeme."},
               {"class": "HEALTH", "kind": "a laboratory result or a vital value", "quote": "Puls: 68/min", "context": "Puls: 68/min."}],
}
# A second recall call on the same marks: it finds other spans than the first (4 of the 5 misses in the dense texts of wide_pilot4 were found by another run).
RECALL_AGAIN = {
    "candidates": [{"number": 1, "class": "NONE"}, {"number": 2, "class": "HEALTH"}],
    "missed": [{"class": "HEALTH", "kind": "a laboratory result or a vital value", "quote": "68/min", "context": "Puls: 68/min."},
               {"class": "HEALTH", "kind": "a finding that the text denies or excludes", "quote": "Ödeme", "context": "keine Ödeme."}],
}
NO_ADDITION = {"candidates": [{"number": 1, "class": "NONE"}, {"number": 2, "class": "NONE"}], "missed": []}


def test_only_a_text_layout_with_eight_health_spans_gets_the_recall_step():
    """14 of the 532 documents of wide_pilot3 are such texts; they hold 43% of the HEALTH spans and 12 of the 15 missed spans of the hand check."""
    assert w.HEALTH_RECALL_MIN == 8 and taxonomy.DOCUMENT[SHEET.document_type].layout == "prose"
    assert w.needs_health_recall(SHEET, DENSE_FOUND) and not w.needs_health_recall(SHEET, DENSE_FOUND[:7])
    assert w.needs_health_recall(SHEET, [*DENSE_FOUND[:4], *GIVEN, *DENSE_FOUND[4:]])  # the HEALTH spans of the sheet count too
    form = WideSheet(**{**vars(SHEET), "document_type": "health_history_questionnaire"})
    assert taxonomy.DOCUMENT[form.document_type].layout == "form" and not w.needs_health_recall(form, DENSE_FOUND)


def test_the_recall_step_counts_every_class_of_the_health_family():
    """A sheet span has its class of label space v2: the test `label == "HEALTH"` counted none of them."""
    classes = taxonomy.FAMILIES["HEALTH"]
    of_sheet = [Span(span.start, span.end, name) for span, name in zip(DENSE_FOUND, classes, strict=True)]  # one span of each of the 8 classes
    assert "MEDICAL_CODE" in classes and w.needs_health_recall(SHEET, of_sheet) and not w.needs_health_recall(SHEET, of_sheet[1:])
    assert w.needs_health_recall(SHEET, [*of_sheet[:3], *DENSE_FOUND[3:]]) and w.needs_health_recall(SHEET, w.as_marks(of_sheet))
    others = [Span(span.start, span.end, name) for span, name in zip(DENSE_FOUND, ("LOCATION", "DATE", "AGE", "NONE", "?1", "PERSON_NAME", "TAX_ID", "BIOMETRIC_ID"))]
    assert not w.needs_health_recall(SHEET, [*others, *DENSE_FOUND[:7]])


def test_a_term_of_a_sheet_span_of_a_health_class_is_looked_for_at_other_places():
    text = "Metformin 850 mg seit 2019. Weiter mit Metformin 850 mg."
    assert strings(text, w.repeated_terms(text, [Span(0, 16, "MEDICATION")])) == [("?1", "Metformin 850 mg")]


def test_a_further_place_of_a_health_term_is_a_candidate_of_the_recall_step():
    """wide_pilot3-es-000014 'contractura lumbar' and de-000089 'Schnittverletzungen': the second place of a term had no span."""
    text = "Asthma seit 2019. Kontrolle wegen des asthma, kein Asthmaspray. TA 140/90, TA erneut. Asthma bronchiale bekannt."
    spans = [Span(0, 6, "HEALTH"), span_of(text, "TA 140/90", "HEALTH"), span_of(text, "Kontrolle", "OCCUPATION"), span_of(text, "Asthma bronchiale", "HEALTH")]
    assert strings(text, w.repeated_terms(text, spans)) == [("?1", "asthma")]  # not inside a word, not on a span, and no term under four characters
    assert w.repeated_terms(text, [span for span in spans if span.label != "HEALTH"]) == []


@pytest.mark.parametrize("term, other", [
    ("Oberbauchschmerzen", "Oberbauchschmerz"),  # wide_pilot4-de-000002: "A: Oberbauchschmerz unklar" had no span in the set and one in 2 of 2 re-runs
    ("Oberbauchschmerz", "Oberbauchschmerzen"),
    ("contractura lumbar", "contractura lumbares"),  # the ending of the last word only
    ("Schnittverletzung", "Schnittverletzungen"),
    ("allergic", "allergy"),
    ("dor lombar intensa", "dor lombar intenso"),
])
def test_a_health_term_with_another_ending_is_a_candidate_of_the_recall_step(term, other):
    """The term without the last 2 letters of its last word, when that word has 6 letters or more, then 0 to 4 letters."""
    text = f"S: {term} seit gestern.\nA: {other} unklar, Verdacht auf Pankreatitis"
    assert strings(text, w.repeated_terms(text, [span_of(text, term, "HEALTH")])) == [("?1", other)]


@pytest.mark.parametrize("term, other", [
    ("Fieber", "Fieberkurve"),  # more than 4 other letters
    ("Asthma", "Asthmaspray"),
    ("Ödeme", "Ödem"),  # a last word under 6 letters keeps its ending
    ("Husten", "Hust3n"),  # a digit is no letter
    ("Gastritis Typ B", "Gastritis Typ C"),  # the last word is short
    ("Migräne", "Migr"),  # shorter than the term without its last 2 letters
    ("contractura lumbar", "contracturas lumbares"),  # another ending of a word that is not the last
    ("HbA1c 7,2 %", "HbA1c 7,2"),  # the term does not end with a word
])
def test_a_word_that_only_starts_like_a_health_term_is_no_candidate(term, other):
    text = f"S: {term} seit gestern.\nA: {other} unklar"
    assert w.repeated_terms(text, [span_of(text, term, "HEALTH")]) == []


def test_each_place_of_a_term_in_any_of_its_forms_is_one_candidate():
    text = "Fieber und Oberbauchschmerzen. Kein Fiebern, Oberbauchschmerz links, Oberbauchschmerzen rechts."
    spans = [span_of(text, "Fieber", "HEALTH"), span_of(text, "Oberbauchschmerzen", "HEALTH")]
    assert strings(text, w.repeated_terms(text, spans)) == [("?1", "Fiebern"), ("?2", "Oberbauchschmerz"), ("?3", "Oberbauchschmerzen")]


def test_the_recall_step_calls_twice_and_the_review_checks_the_union_of_the_additions(monkeypatch):
    """Round 4, verify.annotated: 5 of the 9 dense texts of wide_pilot4 had a missed HEALTH span, and another run found 4 of these 5 misses."""
    checked = {"wrong": [wrong(2, "the start or the end is wrong"), wrong(4, "no person has the fact")],
               "missed": [{"class": "HEALTH", "quote": "68/min", "context": "Puls: 68/min."}]}
    calls = answers(monkeypatch, RECALL, RECALL_AGAIN, checked)
    spans, usage = w.health_recall(None, HEAD, DENSE, [], DENSE_FOUND, [])
    assert strings(DENSE, [span for span in spans if span not in DENSE_FOUND]) == [("HEALTH", "Ödeme"), ("HEALTH", "68/min"), ("HEALTH", "Asthma")]
    assert w.HEALTH_RECALL_CALLS == 2 and len(calls) == 3
    assert set(DENSE_FOUND) <= set(spans) and usage == {key: 3 * count for key, count in USAGE.items()} | {"calls": 3}
    assert calls[0]["schema"] is w.RECALL_SCHEMA and calls[0]["prompt"].startswith(f"{w.RECALL_HEAD}\n{HEAD}\n\nDOCUMENT\nBefund: ⟦HEALTH|Asthma⟧, ")
    assert calls[0]["prompt"].endswith("Kontrolle wegen des ⟦?1|Asthma⟧. Bei ⟦?2|Fieber⟧ sofort melden.")  # the further places of two terms
    assert calls[1]["schema"] is w.RECALL_SCHEMA and calls[1]["prompt"] == calls[0]["prompt"]  # the same marks: the second call does not see the first
    # the review sees the spans of the steps before as done and the union with numbers: a span of both calls once, the longer of two that overlap
    assert calls[2]["schema"] is w.REVIEW_SCHEMA and "keine ⟦1:HEALTH|Ödeme⟧. ⟦2:HEALTH|Puls: 68/min⟧." in calls[2]["prompt"]
    assert "⟦HEALTH|Fieber⟧, " in calls[2]["prompt"] and "wegen des ⟦3:HEALTH|Asthma⟧. Bei ⟦4:HEALTH|Fieber⟧ sofort" in calls[2]["prompt"]


def test_the_recall_step_names_the_kind_of_each_span_and_takes_health_spans_only():
    entry = w.RECALL_SCHEMA["properties"]["missed"]["items"]
    assert entry["properties"]["class"]["enum"] == ["HEALTH"] and entry["properties"]["kind"]["enum"] == list(w.HEALTH_KINDS)
    assert entry["required"] == ["class", "kind", "quote", "context"]
    assert w.RECALL_SCHEMA["properties"]["candidates"]["items"]["properties"]["class"]["enum"] == ["HEALTH", "NONE"]
    recall = w.SYSTEM.split(f'the message starts with "{w.RECALL_HEAD}"')[1]
    for phrase in ("sin [edemas]", "sans [effet indésirable] signalé", "sem [hematúria] significativa", "keine [Ödeme]", "no [fever] or [chills]",
                   "non [vomito] né [diarrea]", "[Frecuencia cardíaca: 68 latidos por minuto]", "A span is a term, never a clause with its verb",
                   "; ".join(w.HEALTH_KINDS)):
        assert phrase in recall


def test_the_recall_step_without_an_addition_makes_no_review_call(monkeypatch):
    calls = answers(monkeypatch, NO_ADDITION, NO_ADDITION)
    spans, usage = w.health_recall(None, HEAD, DENSE, [], DENSE_FOUND, [])
    assert spans == DENSE_FOUND and usage["calls"] == 2 and len(calls) == 2
    calls = answers(monkeypatch, NO_ADDITION, RECALL_AGAIN, NO_CHANGE)  # the additions of one call alone are reviewed too
    spans, usage = w.health_recall(None, HEAD, DENSE, [], DENSE_FOUND, [])
    assert strings(DENSE, [span for span in spans if span not in DENSE_FOUND]) == [("HEALTH", "Ödeme"), ("HEALTH", "68/min"), ("HEALTH", "Fieber")]
    assert usage["calls"] == 3


def test_the_recall_step_asks_once_more_and_then_fails_with_the_tokens_of_its_calls(monkeypatch):
    undecided = {"candidates": [{"number": 1, "class": "HEALTH"}], "missed": []}
    calls = answers(monkeypatch, undecided, RECALL, NO_ADDITION, NO_CHANGE)
    spans, usage = w.health_recall(None, HEAD, DENSE, [], DENSE_FOUND, [])
    assert len(spans) == len(DENSE_FOUND) + 3 and usage["calls"] == 4
    assert "An earlier answer was not usable: no decision for the candidates ?2. Answer again in full." in calls[1]["prompt"]
    assert "An earlier answer was not usable" not in calls[2]["prompt"]  # the second recall call starts new
    answers(monkeypatch, undecided, undecided)
    with pytest.raises(w.NotPlaced, match="health recall not placed: no decision for the candidates \\?2") as problem:
        w.health_recall(None, HEAD, DENSE, [], DENSE_FOUND, [])
    assert problem.value.usage["calls"] == 2
    answers(monkeypatch, RECALL, undecided, undecided)
    with pytest.raises(w.NotPlaced, match="health recall not placed") as problem:  # the second recall call fails: the tokens of the first count too
        w.health_recall(None, HEAD, DENSE, [], DENSE_FOUND, [])
    assert problem.value.usage["calls"] == 3 and problem.value.usage["output_tokens"] == 120
    answers(monkeypatch, RECALL, NO_ADDITION, {"wrong": [wrong(9)], "missed": []}, {"wrong": [wrong(9)], "missed": []})
    with pytest.raises(w.NotPlaced, match="review not placed: no first-step span has the numbers 9") as problem:
        w.health_recall(None, HEAD, DENSE, [], DENSE_FOUND, [])
    assert problem.value.usage["calls"] == 4  # the two recall calls and the two review calls


def test_annotate_runs_the_recall_step_on_a_dense_text_only(monkeypatch):
    """Before the fix annotate() made two calls for every text: es-000014 and pt-000048 kept their misses in 2 of 2 re-runs."""
    first = {"candidates": [], "spans": [{"class": "HEALTH", "quote": term, "context": DENSE[DENSE.index(term) - 2:DENSE.index(term) + len(term) + 1]} for term in TERMS]}
    calls, kind_calls = answers(monkeypatch, first, NO_CHANGE, RECALL, NO_ADDITION, NO_CHANGE), kinds(monkeypatch)
    result = w.annotate(None, SHEET, DENSE, [])
    assert result.usage["calls"] == 6 and len(kind_calls) == 1  # 5 calls of the find steps and the kind call
    assert [call["prompt"].split("\n")[0] for call in calls] == ["Language: English", w.REVIEW_HEAD, w.RECALL_HEAD, w.RECALL_HEAD, w.REVIEW_HEAD]
    found = [(span.start, span.end) for span in DENSE_FOUND]
    assert [DENSE[span.start:span.end] for span in result.types if (span.start, span.end) not in found] == ["Ödeme", "Puls: 68/min", "Asthma"]
    assert {span.label for span in result.types} == {"HEALTH_CONDITION"} and len(result.types) == 11
    seven = {"candidates": [], "spans": first["spans"][:7]}
    calls = answers(monkeypatch, seven, NO_CHANGE)
    result = w.annotate(None, SHEET, DENSE, [])
    assert [(span.start, span.end) for span in result.types] == found[:7] and len(calls) == 2  # a text with seven HEALTH spans is not changed
    assert result.usage["calls"] == 3


def test_annotate_gives_the_tokens_of_all_calls_when_the_recall_step_fails(monkeypatch):
    first = {"candidates": [], "spans": [{"class": "HEALTH", "quote": term, "context": DENSE[DENSE.index(term) - 2:DENSE.index(term) + len(term) + 1]} for term in TERMS]}
    unplaced = {"candidates": [{"number": 1, "class": "NONE"}, {"number": 2, "class": "NONE"}],
                "missed": [{"class": "HEALTH", "kind": "a diagnosis or a condition", "quote": "Rheuma", "context": "kein Rheuma"}]}
    answers(monkeypatch, first, NO_CHANGE, unplaced, unplaced)
    with pytest.raises(w.NotPlaced, match="health recall not placed: HEALTH quote 'Rheuma'") as problem:
        w.annotate(None, SHEET, DENSE, [])
    assert problem.value.usage["calls"] == 4 and problem.value.usage["output_tokens"] == 160


# ---- code checks of the places after the last step --------------------------------------------------------------

def test_a_second_place_of_a_sheet_place_without_a_span_rejects_the_document(monkeypatch):
    """wide_pilot3-es-000091: 'País: Argentina' had the sheet span, '[x] Residente fiscal solo en Argentina' had none (1 of 2 runs).
    wide_pilot2-pt-000173: '"text": "Português (Portugal)"'. 2 of 1,635 pilot documents."""
    text = "País: Argentina\n[x] Residente fiscal solo en Argentina   [ ] Residente fiscal en otro país\nBanco: Banco Sur"
    given = [span_of(text, "Argentina", "LOCATION"), span_of(text, "Banco Sur", "ORGANIZATION")]
    with pytest.raises(w.UnlabelledPlace, match="place or organisation of the sheet without a span: ente fiscal solo en Argentina   \\[ \\] Residente fis") as problem:
        w.check_places(text, given, given, Counter(calls=2))
    assert isinstance(problem.value, w.NotPlaced) and problem.value.usage == {"calls": 2}
    second = Span(text.rindex("Argentina"), text.rindex("Argentina") + 9, "LOCATION")
    w.check_places(text, given, [*given, second], Counter())  # the model labelled the second place: nothing to reject
    answers(monkeypatch, {"candidates": [], "spans": []}, NO_CHANGE)
    with pytest.raises(w.UnlabelledPlace) as problem:
        w.annotate(None, SHEET, text, given)
    assert problem.value.usage["calls"] == 2  # the tokens of both steps go to the manifest


@pytest.mark.parametrize("text", [
    "Stadt: Zürich\nzeitzone: Europa/Zürich",  # wide_pilot3-de-000085: a time zone
    "País: Portugal\nsite: www.portugal.example.org e Portugal.pt",
    "Ville: Lille\nfichier: export_Lille_2024.csv",
    "Ort: Wien\nWiener Linien, Wienerwald",  # inside a longer word
])
def test_a_sheet_place_inside_a_technical_string_or_a_longer_word_is_no_second_place(text):
    value = text.split(": ")[1].split("\n")[0]
    given = [span_of(text, value, "LOCATION")]
    w.check_places(text, given, given, Counter())


@pytest.mark.parametrize("text, place, name", [
    ("Entreprise d'assurance agréée par la Banque nationale de Belgique", "Belgique", "Banque nationale de Belgique"),  # wide_pilot3-fr-000042
    ("Amtsgericht Esslingen\nZivilabteilung", "Esslingen", "Amtsgericht Esslingen"),  # wide_pilot2-de-000028
    ("Questura di Ferrara - Ufficio Immigrazione", "Ferrara", "Questura di Ferrara"),  # wide_pilot2-it-000184
    ("Staffing shortages at Shepparton hospital have reached", "Shepparton", "Shepparton hospital"),  # wide_pilot2-en-000053
    ("udienza presso il Tribunale civile di Verona.", "Verona", "Tribunale civile di Verona"),  # wide_pilot-it-000179
    ("heard at Birmingham Crown Court on Monday", "Birmingham", "Birmingham Crown Court"),
    ("liberado pela Câmara Municipal de Braga", "Braga", "Câmara Municipal de Braga"),
    ("remitido por el Hospital Universitario de Getafe", "Getafe", "Hospital Universitario de Getafe"),
])
def test_a_place_of_the_model_inside_the_name_of_a_body_rejects_the_document(text, place, name):
    """Before the fix 'Banque nationale de [Belgique]' was accepted with a LOCATION span and no ORGANIZATION span.
    4 of the 2,647 documents of the three pilot sets have such a span in their final text; all 4 are label errors."""
    with pytest.raises(w.PlaceInName, match=f"place inside the name of a body: {name}$") as problem:
        w.check_places(text, [], [span_of(text, place, "LOCATION")], Counter(calls=2))
    assert problem.value.usage == {"calls": 2}
    whole = [span_of(text, name, "ORGANIZATION")]
    w.check_places(text, [], whole, Counter())  # the right span: one ORGANIZATION with the place inside


@pytest.mark.parametrize("text, place", [
    ("Bonitätsauskunft der Filiale Velden", "Velden"),  # a branch keeps its place (rule text)
    ("vive in provincia di Genova?", "Genova"),
    ("# Data centre de Lille, salle 2", "Lille"),
    ("Sucursal Chihuahua Centro", "Chihuahua"),
    ("a consultation at the clinic in Graz", "Graz"),
    ("regido por las leyes de la provincia de Québec", "Québec"),
    ("Hospital, Madrid", "Madrid"),
    ("Bank transfer received.\nLeeds, 3 May", "Leeds"),  # the body noun stands in another line
])
def test_a_place_that_only_says_where_something_is_keeps_its_label(text, place):
    w.check_places(text, [], [span_of(text, place, "LOCATION")], Counter())


def test_a_place_of_the_sheet_after_a_body_noun_is_left_to_the_organisation_span_of_the_model():
    """A sheet town inside a name is the case of the first PlaceInName check (check_names): the model reports the whole name."""
    text = "Stadtspital Ittigen"
    given = [span_of(text, "Ittigen", "LOCATION")]
    w.check_places(text, given, given, Counter())


def test_annotate_runs_the_find_steps_and_the_kind_step_and_adds_their_usage(monkeypatch):
    calls, kind_calls = answers(monkeypatch, GOOD, {"wrong": [wrong(1)], "missed": []}), kinds(monkeypatch, {"asthma": "allergy_or_intolerance"})
    result = w.annotate(None, SHEET, TEXT, GIVEN)
    assert isinstance(result, w.Annotated) and result.dropped == []
    assert [(span.label, TEXT[span.start:span.end], kind) for span, kind in result.types.items()] == [
        ("AMOUNT", "EUR 35.00", "monetary_amount"), ("DATE", "22 August 2025", "date_event"), ("HEALTH_CONDITION", "asthma", "allergy_or_intolerance")]
    assert result.usage == {"input_tokens": 300, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 27000, "output_tokens": 120, "calls": 3}
    assert calls[0]["prompt"].startswith(HEAD) and calls[1]["prompt"].startswith(f"{w.REVIEW_HEAD}\n{HEAD}")  # the head comes from the sheet
    # one kind call for the span that code did not type; it sees the span with its family name and every other span of the document as a mark
    assert len(kind_calls) == 1 and kind_calls[0]["spans"] == [span_of(TEXT, "asthma", "HEALTH")]
    assert kind_calls[0]["head"].startswith(HEAD) and calls[0]["prompt"].startswith(kind_calls[0]["head"] + "\n\nDOCUMENT\n")  # the head of the find steps
    assert sorted(kind_calls[0]["marks"]) == sorted([*GIVEN, *FOUND[1:]])


def test_the_kind_step_gives_every_new_span_one_type_and_the_class_of_its_type(monkeypatch):
    """Decision D37 (M11): the model finds HEALTH, LOCATION and DATE; the type of the kind step gives the class of label space v2."""
    text = ("2026-03-02 09:14:07 Anna Keller aus Bayern, geboren in Kassel, wohnt in Graz. Metformin 850 mg, Depression, raucht 10 Zigaretten am Tag.\n"
            "Termin am 3. März, 40 Euro. Diagnose E11.9, Kontrolle in Bayern.")
    given = [span_of(text, "Anna Keller", "PERSON_NAME"), span_of(text, "Bayern", "REGION_OR_COUNTRY"), span_of(text, "Metformin 850 mg", "MEDICATION"),
             span_of(text, "E11.9", "MEDICAL_CODE")]
    first = {"candidates": [{"number": 1, "class": "DATE"}, {"number": 2, "class": "AMOUNT"}], "spans": [
        {"class": "LOCATION", "quote": "Kassel", "context": "geboren in Kassel,"}, {"class": "LOCATION", "quote": "Graz", "context": "wohnt in Graz."},
        {"class": "HEALTH", "quote": "Depression", "context": "850 mg, Depression, raucht"}, {"class": "HEALTH", "quote": "10 Zigaretten am Tag", "context": "raucht 10 Zigaretten am Tag."},
        {"class": "LOCATION", "quote": "Bayern", "context": "Kontrolle in Bayern."}]}
    named = {"Kassel": "place_of_birth", "Bayern": "region_or_state", "Depression": "mental_health_condition", "10 Zigaretten am Tag": "tobacco_use"}
    calls, kind_calls = answers(monkeypatch, first, NO_CHANGE), kinds(monkeypatch, named)
    result = w.annotate(None, SHEET, text, given)
    # the sheet spans of the annotated classes are marks with the name of their family; a closed class keeps its name
    assert calls[0]["prompt"].endswith(
        "DOCUMENT\n⟦DATE|2026-03-02 09:14:07⟧ ⟦PERSON_NAME|Anna Keller⟧ aus ⟦LOCATION|Bayern⟧, geboren in Kassel, wohnt in Graz. ⟦HEALTH|Metformin 850 mg⟧, "
        "Depression, raucht 10 Zigaretten am Tag.\nTermin am ⟦?1|3. März⟧, ⟦?2|40 Euro⟧. Diagnose ⟦MEDICAL_CODE|E11.9⟧, Kontrolle in Bayern.")
    assert [(span.label, text[span.start:span.end], kind) for span, kind in result.types.items()] == [
        ("TIMESTAMP", "2026-03-02 09:14:07", "datetime_timestamp"), ("PLACE_OF_BIRTH", "Kassel", "place_of_birth"), ("LOCATION", "Graz", "city"),
        ("MENTAL_HEALTH", "Depression", "mental_health_condition"), ("SUBSTANCE_USE", "10 Zigaretten am Tag", "tobacco_use"),
        ("DATE", "3. März", "date_event"), ("AMOUNT", "40 Euro", "monetary_amount"), ("REGION_OR_COUNTRY", "Bayern", "region_or_state")]
    for span, kind in result.types.items():
        assert span.label in w.ANNOTATED and taxonomy.ENTITY[kind].label_class == span.label
    assert not set(result.types) & set(given) and result.usage["calls"] == 3
    # the kind call: the 5 spans that code did not type, with family names; the marks are the sheet spans as the find steps show them and the new spans
    assert [(span.label, text[span.start:span.end]) for span in kind_calls[0]["spans"]] == [
        ("LOCATION", "Kassel"), ("LOCATION", "Graz"), ("HEALTH", "Depression"), ("HEALTH", "10 Zigaretten am Tag"), ("LOCATION", "Bayern")]
    labels = Counter(mark.label for mark in kind_calls[0]["marks"])
    assert labels == {"PERSON_NAME": 1, "LOCATION": 4, "HEALTH": 3, "MEDICAL_CODE": 1, "DATE": 2, "AMOUNT": 1}


def test_a_document_whose_new_spans_are_all_dates_and_amounts_makes_no_kind_call(monkeypatch):
    text = "2026-03-02 09:14:07 Anna Keller paid EUR 35.00 on 22 August 2025."
    first = {"candidates": [{"number": 1, "class": "AMOUNT"}, {"number": 2, "class": "DATE"}], "spans": []}
    answers(monkeypatch, first, NO_CHANGE)
    kind_calls = kinds(monkeypatch)
    result = w.annotate(None, SHEET, text, [span_of(text, "Anna Keller", "PERSON_NAME")])
    assert kind_calls == [] and result.usage["calls"] == 2 and result.usage["output_tokens"] == 80
    assert [(span.label, kind) for span, kind in result.types.items()] == [("TIMESTAMP", "datetime_timestamp"), ("AMOUNT", "monetary_amount"), ("DATE", "date_event")]
    answers(monkeypatch, {"candidates": [{"number": 1, "class": "NONE"}, {"number": 2, "class": "NONE"}], "spans": []}, NO_CHANGE)
    assert list(w.annotate(None, SHEET, text.partition(" ")[2].partition(" ")[2], []).types.values()) == []  # no new span at all: no kind call either
    assert kind_calls == []


def test_annotate_gives_the_tokens_of_all_calls_when_the_kind_step_fails(monkeypatch):
    answers(monkeypatch, GOOD, NO_CHANGE)
    kinds(monkeypatch)

    def model_kinds(client, head, text, marks, spans):
        raise w.NotPlaced("kinds not placed: span 1 has no type", {key: 2 * count for key, count in USAGE.items()} | {"calls": 2})

    monkeypatch.setattr(w.wide_kind_model, "model_kinds", model_kinds)
    with pytest.raises(w.NotPlaced, match="kinds not placed: span 1 has no type") as problem:
        w.annotate(None, SHEET, TEXT, GIVEN)
    assert problem.value.usage["calls"] == 4 and problem.value.usage["output_tokens"] == 160  # the two find calls and the two kind calls


# ---- the answers that cannot be used (final step, item 3) ---------------------------------------------------

CUT = {"stop_reason": "max_tokens", "problems": ["the answer stopped at the token limit"]}
UNPLACED = {"step": "find", "stop_reason": "end_turn", "problems": ["HEALTH quote 'asthma' in context 'she had asthma'", "no decision for the candidates ?2"]}
# Step name -> (the call of the step with the list for its unusable answers, the text of the call, an answer that the step can use).
STEPS = {
    "find": (lambda unusable: w.first_step(None, HEAD, TEXT, GIVEN, unusable), TEXT, GOOD),
    "review": (lambda unusable: w.review(None, HEAD, TEXT, GIVEN, FOUND, unusable), TEXT, NO_CHANGE),
    "recall": (lambda unusable: w.health_additions(None, HEAD, DENSE, DENSE_FOUND, unusable), DENSE, NO_ADDITION),
}


@pytest.mark.parametrize("step", list(STEPS))
def test_the_retry_after_a_stop_at_the_token_limit_gets_a_larger_limit_and_the_stop_is_logged(step, monkeypatch):
    """Pilot 5b: 5 calls reached the limit, and the retry had the same limit (4000 + one token per character of the text)."""
    run, text, usable = STEPS[step]
    calls, unusable = answers(monkeypatch, None, usable), []
    _, usage = run(unusable)
    first = 4000 + len(text)
    assert [call["max_tokens"] for call in calls] == [first, 2 * first] and usage["calls"] == 2
    assert unusable == [{"step": step, **CUT}] and CUT["problems"] == [w.CUT_OFF]


def test_an_answer_that_is_not_usable_for_another_reason_is_logged_with_its_problems_and_keeps_the_limit(monkeypatch):
    calls, unusable = answers(monkeypatch, BAD, GOOD), []
    spans, _ = w.first_step(None, HEAD, TEXT, GIVEN, unusable)
    assert spans == FOUND and [call["max_tokens"] for call in calls] == [4000 + len(TEXT)] * 2
    assert unusable == [UNPLACED]
    calls, unusable = answers(monkeypatch, {"wrong": [wrong(9)], "missed": []}, NO_CHANGE), []
    w.review(None, HEAD, TEXT, GIVEN, FOUND, unusable)
    assert unusable == [{"step": "review", "stop_reason": "end_turn", "problems": ["no first-step span has the numbers 9"]}]
    answers(monkeypatch, GOOD)
    unusable = []
    w.first_step(None, HEAD, TEXT, GIVEN, unusable)
    assert unusable == []  # an answer that the step can use leaves no entry


@pytest.mark.parametrize("length, retry", [(9000, 21333), (17333, 21333), (17334, 21334), (30000, 34000)])
def test_the_larger_limit_stays_under_the_most_tokens_of_a_call_and_never_under_the_first_limit(length, retry, monkeypatch):
    """The SDK refuses a call without streaming over 21,333 tokens (wide_write.WRITE_TOKENS_MOST): the retry gets twice the first limit up to
    that number. A text whose first limit is over it already keeps its first limit."""
    calls = answers(monkeypatch, None, None)
    with pytest.raises(w.NotPlaced, match="annotation not placed: the answer stopped at the token limit"):
        w.first_step(None, HEAD, "x" * length, [], [])
    assert w.MOST_TOKENS == 21333 and [call["max_tokens"] for call in calls] == [4000 + length, retry]


def test_two_answers_at_the_token_limit_reject_the_document_with_both_entries(monkeypatch):
    answers(monkeypatch, None, None)
    with pytest.raises(w.NotPlaced, match="annotation not placed: the answer stopped at the token limit") as problem:
        w.annotate(None, SHEET, TEXT, GIVEN)
    assert problem.value.unusable == ({"step": "find", **CUT}, {"step": "find", **CUT}) and problem.value.usage["calls"] == 2
    answers(monkeypatch, GOOD, None, None)
    with pytest.raises(w.NotPlaced, match="review not placed: the answer stopped at the token limit") as problem:
        w.annotate(None, SHEET, TEXT, GIVEN)
    assert problem.value.unusable == ({"step": "review", **CUT}, {"step": "review", **CUT}) and problem.value.usage["calls"] == 3


def test_annotate_returns_the_unusable_answers_of_every_step_in_call_order(monkeypatch):
    """Pilot 5b: 20 of 1,184 passes needed the second find answer, and no log said why the first was not usable."""
    answers(monkeypatch, BAD, GOOD, None, NO_CHANGE)
    kinds(monkeypatch)
    result = w.annotate(None, SHEET, TEXT, GIVEN)
    assert result.unusable == (UNPLACED, {"step": "review", **CUT}) and result.usage["calls"] == 5  # four find calls and the kind call
    assert len(result.types) == 4
    answers(monkeypatch, GOOD, NO_CHANGE)
    assert w.annotate(None, SHEET, TEXT, GIVEN).unusable == ()


def test_the_recall_step_logs_its_unusable_answers_and_those_of_its_review(monkeypatch):
    undecided = {"candidates": [{"number": 1, "class": "HEALTH"}], "missed": []}
    answers(monkeypatch, undecided, RECALL, NO_ADDITION, None, NO_CHANGE)
    unusable: list[dict] = []
    spans, usage = w.health_recall(None, HEAD, DENSE, [], DENSE_FOUND, unusable)
    assert usage["calls"] == 5 and len(spans) == len(DENSE_FOUND) + 3
    assert unusable == [{"step": "recall", "stop_reason": "end_turn", "problems": ["no decision for the candidates ?2"]}, {"step": "review", **CUT}]


def test_a_document_that_is_rejected_after_an_unusable_answer_keeps_the_entry(monkeypatch):
    """The entries reach the row also when another check rejects the document: the kind step, or a place of the sheet without a span."""
    answers(monkeypatch, BAD, GOOD, NO_CHANGE)
    kinds(monkeypatch)

    def model_kinds(client, head, text, marks, spans):
        raise w.NotPlaced("kinds not placed: span 1 has no type", {**USAGE, "calls": 2})

    monkeypatch.setattr(w.wide_kind_model, "model_kinds", model_kinds)
    with pytest.raises(w.NotPlaced, match="kinds not placed") as problem:
        w.annotate(None, SHEET, TEXT, GIVEN)
    assert problem.value.unusable == (UNPLACED,) and problem.value.usage["calls"] == 5
    text = "País: Argentina\nResidente fiscal solo en Argentina."
    unplaced = {"candidates": [], "spans": [{"class": "HEALTH", "quote": "asma", "context": "tiene asma"}]}
    answers(monkeypatch, unplaced, {"candidates": [], "spans": []}, NO_CHANGE)
    with pytest.raises(w.UnlabelledPlace, match="fiscal solo en Argentina") as problem:
        w.annotate(None, SHEET, text, [span_of(text, "Argentina", "REGION_OR_COUNTRY")])
    assert problem.value.unusable == ({"step": "find", "stop_reason": "end_turn", "problems": ["HEALTH quote 'asma' in context 'tiene asma'"]},)
    assert problem.value.usage["calls"] == 3


def test_a_refusal_after_an_unusable_answer_rejects_the_document_with_the_entry_and_the_tokens_of_the_steps_before(monkeypatch):
    """Fix round 1 of the final step, item 3: a response that did not end by itself (write.finished_answer raises Rejected for a refusal)
    left annotate() as a plain Rejected, so the row of the document lost the entries of the answers before it."""
    answers(monkeypatch, None, Rejected("stop_reason refusal"))  # the find call after a cut answer is refused
    with pytest.raises(w.NotFinished, match="^stop_reason refusal$") as problem:
        w.annotate(None, SHEET, TEXT, GIVEN)
    assert problem.value.unusable == ({"step": "find", **CUT},) and problem.value.usage == {}  # no step ended, so no tokens are known
    answers(monkeypatch, BAD, GOOD, Rejected("stop_reason refusal"))  # the review is refused
    with pytest.raises(w.NotFinished, match="^stop_reason refusal$") as problem:
        w.annotate(None, SHEET, TEXT, GIVEN)
    assert problem.value.unusable == (UNPLACED,) and problem.value.usage == {**{key: 2 * count for key, count in USAGE.items()}, "calls": 2}


def test_a_refusal_of_the_kind_call_or_of_the_first_call_leaves_the_pass_in_the_same_way_and_a_reject_of_code_before_a_call_does_not(monkeypatch):
    answers(monkeypatch, BAD, GOOD, NO_CHANGE)
    kinds(monkeypatch)

    def model_kinds(client, head, text, marks, spans):
        raise Rejected("stop_reason refusal")

    monkeypatch.setattr(w.wide_kind_model, "model_kinds", model_kinds)
    with pytest.raises(w.NotFinished, match="^stop_reason refusal$") as problem:
        w.annotate(None, SHEET, TEXT, GIVEN)
    assert problem.value.unusable == (UNPLACED,) and problem.value.usage["calls"] == 3
    answers(monkeypatch, Rejected("stop_reason refusal"))
    with pytest.raises(w.NotFinished, match="^stop_reason refusal$") as problem:
        w.annotate(None, SHEET, TEXT, GIVEN)
    assert (problem.value.unusable, problem.value.usage) == ((), {}) and isinstance(problem.value, w.NotPlaced)
    # A text with a mark character is rejected before a call: it has no tokens and no entries, and stays a plain Rejected.
    with pytest.raises(Rejected, match="mark character") as problem:
        w.annotate(None, SHEET, TEXT + w.OPEN, GIVEN)
    assert not isinstance(problem.value, w.NotPlaced)


def test_a_result_and_a_reject_that_a_caller_builds_without_entries_have_none():
    """wide_kind_model, wide_remap and the tests of other packages build Annotated and NotPlaced with the arguments of before."""
    assert w.Annotated({}, [], {"calls": 2}).unusable == () and w.NotPlaced("review not placed", {"calls": 2}).unusable == ()
    assert w.PlaceInName("place inside the name of a body", {"calls": 1}, ({"step": "find", **CUT},)).unusable == ({"step": "find", **CUT},)


@pytest.mark.parametrize("named", [{"asthma": "city"}, {"nurse": "diagnosis_or_condition"}])
def test_a_type_of_another_family_than_its_span_is_an_error_of_the_kind_step(named, monkeypatch):
    """wide_kind_model checks its answer against KIND_TYPES; the annotator checks the class of the type against the taxonomy."""
    answers(monkeypatch, GOOD, NO_CHANGE)
    kinds(monkeypatch, named)
    with pytest.raises(ValueError, match="the kind step gave the type"):
        w.annotate(None, SHEET, TEXT, GIVEN)


def test_a_code_in_a_health_span_gets_its_closed_class_and_the_caller_rejects_it(monkeypatch):
    """Decision D33.3: MEDICAL_CODE is closed in a new document. The pass returns the span with its class; wide_write.generate rejects it."""
    text = "Diagnose: E11.9 laut Arztbrief"
    answers(monkeypatch, {"candidates": [], "spans": [{"class": "HEALTH", "quote": "E11.9", "context": "Diagnose: E11.9 laut"}]}, NO_CHANGE)
    kind_calls = kinds(monkeypatch)
    monkeypatch.setattr(w.wide_kinds, "code_kind", lambda text, span, layout: "diagnosis_code")
    result = w.annotate(None, SHEET, text, [])
    assert result.types == {span_of(text, "E11.9", "MEDICAL_CODE"): "diagnosis_code"} and "MEDICAL_CODE" not in w.ANNOTATED and kind_calls == []


def test_the_code_checks_before_and_after_the_find_steps_read_the_family_of_a_sheet_span():
    """The literals "DATE", "LOCATION" and "ORGANIZATION" missed the sheet spans of TIMESTAMP, REGION_OR_COUNTRY and PLACE_OF_BIRTH."""
    log = "2026-02-11 21:52:52,114 INFO  [anpr.match] plate read"
    assert w.replaced_dates(SHEET, log, [span_of(log, "2026-02-11 21:52:52", "TIMESTAMP")]) == [span_of(log, "2026-02-11 21:52:52", "TIMESTAMP")]
    born = "geboren am 13.01.2023 09:14 in Graz"
    with pytest.raises(Rejected, match="DATE after a birth cue"):
        w.check_dates(SHEET, born, [span_of(born, "13.01.2023 09:14", "TIMESTAMP")], [], [])
    text = "Land: Bayern\nGeburtsort: Kassel\n[x] wohnhaft in Bayern, nicht in Kassel"
    for value, name in (("Bayern", "REGION_OR_COUNTRY"), ("Kassel", "PLACE_OF_BIRTH")):
        given = [span_of(text, value, name)]
        with pytest.raises(w.UnlabelledPlace, match=f"{value}"):
            w.check_places(text, given, given, Counter())
    body = "Klinikum Kassel\nGeburtsort: Kassel"
    places = [Span(match.start(), match.end(), "PLACE_OF_BIRTH") for match in re.finditer("Kassel", body)]
    with pytest.raises(w.PlaceInName, match="place of the sheet inside the name of an organisation: Klinikum Kassel"):
        w.check_names(body, [Span(0, 15, "ORGANIZATION")], places, Counter())
    w.check_places(body, places, places, Counter())  # a sheet place after a body noun is left to check_names, in every class of the family


def test_annotate_gives_the_tokens_of_both_steps_when_the_review_fails(monkeypatch):
    unplaced = {"wrong": [], "missed": [{"class": "HEALTH", "quote": "asthma", "context": "she had asthma"}]}
    answers(monkeypatch, GOOD, unplaced, unplaced)
    with pytest.raises(Rejected, match="review not placed") as problem:
        w.annotate(None, SHEET, TEXT, GIVEN)
    assert isinstance(problem.value, w.NotPlaced) and problem.value.usage["calls"] == 3 and problem.value.usage["output_tokens"] == 120


def test_annotate_gives_the_tokens_of_all_calls_when_a_place_of_the_sheet_stands_in_a_name(monkeypatch):
    answers(monkeypatch, {"candidates": [], "spans": []}, {"wrong": [], "missed": [BODY_NAME]})
    with pytest.raises(w.PlaceInName, match="Stadtspital Ittigen") as problem:
        w.annotate(None, SHEET, BODY, PLACES)
    assert problem.value.usage["calls"] == 2 and problem.value.usage["output_tokens"] == 80


def test_annotate_puts_no_span_on_a_lookalike_of_the_sheet(monkeypatch):
    """'Stock location code: 11-03-1976' got a DATE label: the regex proposed it and the model confirmed it."""
    text = "Stock location code: 11-03-1976\nCompleted: 7 March 2024"
    first = {"candidates": [{"number": 1, "class": "DATE"}], "spans": [{"class": "DATE", "quote": "11-03-1976", "context": "code: 11-03-1976"}]}
    again = {"wrong": [], "missed": [{"class": "DATE", "quote": "11-03-1976", "context": "code: 11-03-1976"}]}
    calls = answers(monkeypatch, first, again)
    kinds(monkeypatch)
    spans = list(w.annotate(None, sheet(lookalike("V1", "11-03-1976")), text, []).types)
    assert strings(text, spans) == [("DATE", "7 March 2024")]
    assert calls[0]["prompt"].endswith("DOCUMENT\nStock location code: ⟦NONE|11-03-1976⟧\nCompleted: ⟦?1|7 March 2024⟧")
    assert "⟦NONE|11-03-1976⟧" in calls[1]["prompt"]


def test_annotate_labels_the_time_stamps_by_code_and_shows_them_to_the_model_as_done(monkeypatch):
    """wide_pilot-fr-000071: 12 time stamps of a log had a label in one run and none in the next. Now the model does not decide them."""
    text = "11-29 09:14:02.113  1842 I App: start\n11-29 09:14:02.140  1842 D App: user from Graz, call back on 3 March"
    first = {"candidates": [{"number": 1, "class": "DATE"}], "spans": [{"class": "LOCATION", "quote": "Graz", "context": "user from Graz, call"}]}
    calls = answers(monkeypatch, first, NO_CHANGE)
    kinds(monkeypatch)
    result = w.annotate(None, SHEET, text, [])
    assert strings(text, list(result.types)) == [("TIMESTAMP", "11-29 09:14:02.113"), ("TIMESTAMP", "11-29 09:14:02.140"), ("LOCATION", "Graz"), ("DATE", "3 March")]
    assert calls[0]["prompt"].endswith("⟦DATE|11-29 09:14:02.113⟧  1842 I App: start\n⟦DATE|11-29 09:14:02.140⟧  1842 D App: user from Graz, call back on ⟦?1|3 March⟧")
    assert "⟦DATE|11-29 09:14:02.140⟧" in calls[1]["prompt"] and result.usage["calls"] == 3  # the marks of the find steps show the family DATE
    assert "Code also labelled the time stamps and the full dates in digits by their shape" in w.SYSTEM


def test_a_time_stamp_keeps_the_clock_time_that_is_a_lookalike_of_the_sheet(monkeypatch):
    """The look-alike "17:55" (a clock time alone) has no date shape, so code does not block it: after a day it is the end of the
    time stamp (wide_pilot-de-000089). wide_write.check_lookalikes decides what a span on a look-alike means."""
    text = "Erstellt am: 17.02.2025, 17:55 Uhr"
    answers(monkeypatch, {"candidates": [], "spans": []}, NO_CHANGE)
    kinds(monkeypatch)
    spans = list(w.annotate(None, sheet(lookalike("V1", "17:55")), text, []).types)
    assert strings(text, spans) == [("TIMESTAMP", "17.02.2025, 17:55 Uhr")]


def test_annotate_rejects_a_text_with_a_mark_character(monkeypatch):
    answers(monkeypatch)
    with pytest.raises(Rejected, match="mark character"):
        w.annotate(None, SHEET, "a ⟦V3⟧ that was not replaced", [])


# ---- ask() with a client that is not called ---------------------------------------------------------------------

class Client:
    """Stands in for anthropic.Anthropic: keeps the request and gives one response."""

    def __init__(self, stop_reason: str, text: str = "{}") -> None:
        usage = SimpleNamespace(input_tokens=7, cache_creation_input_tokens=None, cache_read_input_tokens=9000, output_tokens=3)
        content = [SimpleNamespace(type="thinking", thinking="..."), SimpleNamespace(type="text", text=text)]
        self.response = SimpleNamespace(stop_reason=stop_reason, content=content, usage=usage)
        self.messages = SimpleNamespace(create=self.create)
        self.request: dict = {}

    def create(self, **request):
        self.request = request
        return self.response


def test_ask_sends_the_cached_system_prompt_and_lets_the_model_think():
    client = Client("end_turn", '{"wrong": [{"number": 2, "rule": "an implied fact"}], "missed": []}')
    answer, usage = w.ask(client, "the prompt", w.REVIEW_SCHEMA, "high", max_tokens=5000)
    assert answer == {"wrong": [wrong(2, "an implied fact")], "missed": []}
    assert usage == {"input_tokens": 7, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 9000, "output_tokens": 3}
    assert client.request["system"] == [{"type": "text", "text": w.SYSTEM, "cache_control": {"type": "ephemeral"}}]  # the same block for both steps
    assert client.request["thinking"] == {"type": "adaptive"} and client.request["model"] == "claude-sonnet-5-5"
    assert client.request["output_config"] == {"effort": "high", "format": {"type": "json_schema", "schema": w.REVIEW_SCHEMA}}


def test_ask_gives_no_answer_at_the_token_limit_and_rejects_every_other_stop():
    answer, usage = w.ask(Client("max_tokens"), "the prompt", w.SCHEMA, "high", max_tokens=5000)
    assert answer is None and usage["output_tokens"] == 3
    with pytest.raises(Rejected, match="stop_reason refusal"):
        w.ask(Client("refusal"), "the prompt", w.SCHEMA, "high", max_tokens=5000)


def test_ask_gives_no_answer_at_the_token_limit_also_when_a_text_block_stands_before_the_cut():
    """Sonnet 5.5 sometimes opens a thinking block after its answer and fills the token limit with it (write.finished_answer). Until the final
    step (item 3) the annotator kept such an answer. Pilot 5b accepted 3 documents after such a call, and no log could show that the text
    block was whole. Now every stop at the limit is an unusable answer: the step asks again with a larger limit."""
    client = Client("max_tokens", '{"spans": []}')
    client.response.content.append(SimpleNamespace(type="thinking", thinking="..."))
    answer, usage = w.ask(client, "the prompt", w.SCHEMA, "high", max_tokens=5000)
    assert answer is None and usage["output_tokens"] == 3


def test_a_stop_at_the_limit_after_the_answer_counts_only_for_a_caller_that_says_so():
    """write.call (the writer and the reviewer, which have one call and no retry) keeps the answer that stands before the cut; the annotator
    calls and the kind call do not."""
    answer, thinking = SimpleNamespace(type="text", text='{"spans": []}'), SimpleNamespace(type="thinking", thinking="...")
    cut_after = SimpleNamespace(stop_reason="max_tokens", content=[thinking, answer, thinking])
    assert write.finished_answer(cut_after) is None and write.finished_answer(cut_after, cut_after_answer=True) == '{"spans": []}'
    cut_inside = SimpleNamespace(stop_reason="max_tokens", content=[thinking, SimpleNamespace(type="text", text='{"spa')])
    assert write.finished_answer(cut_inside) is None and write.finished_answer(cut_inside, cut_after_answer=True) is None
    finished = SimpleNamespace(stop_reason="end_turn", content=[thinking, answer])
    assert write.finished_answer(finished) == write.finished_answer(finished, cut_after_answer=True) == '{"spans": []}'
    with pytest.raises(Rejected, match="stop_reason refusal"):
        write.finished_answer(SimpleNamespace(stop_reason="refusal", content=[answer]))


# ---- agreement and the gate -------------------------------------------------------------------------------

def test_agreement_counts_exact_spans_per_class():
    run_a = [Span(0, 4, "HEALTH"), Span(10, 14, "HEALTH"), Span(20, 30, "DATE"), Span(40, 44, "AGE")]
    run_b = [Span(0, 4, "HEALTH"), Span(10, 16, "HEALTH"), Span(18, 19, "HEALTH"), Span(20, 30, "DATE"), Span(50, 54, "LOCATION")]
    assert w.agreement(run_a, run_b) == {
        "AGE": {"spans_a": 1, "spans_b": 0, "both": 0, "precision": None, "recall": 0.0, "f1": 0.0},
        "DATE": {"spans_a": 1, "spans_b": 1, "both": 1, "precision": 1.0, "recall": 1.0, "f1": 1.0},
        "HEALTH": {"spans_a": 2, "spans_b": 3, "both": 1, "precision": 0.3333, "recall": 0.5, "f1": 0.4},
        "LOCATION": {"spans_a": 0, "spans_b": 1, "both": 0, "precision": 0.0, "recall": None, "f1": 0.0},
    }
    assert w.agreement(run_a, run_a)["HEALTH"]["f1"] == 1.0
    assert w.agreement([], []) == {}
    assert w.agreement([Span(0, 4, "HEALTH")], [Span(0, 4, "AGE")]) == {  # the same characters with another class do not agree
        "AGE": {"spans_a": 0, "spans_b": 1, "both": 0, "precision": 0.0, "recall": None, "f1": 0.0},
        "HEALTH": {"spans_a": 1, "spans_b": 0, "both": 0, "precision": None, "recall": 0.0, "f1": 0.0},
    }


def gate_run(monkeypatch, runs: list[dict[Span, str]], again: dict[Span, str] | None = None) -> tuple[list, list]:
    """Stand-ins for the calls of the gate: annotate gives `runs` in turn, and the second kind call (kind_step) gives `again`, or the kinds of
    the first run once more. Return the lists that collect the annotate calls (sheet id, spans) and the kind calls (marks, spans)."""
    seen, kind_calls, queue = [], [], list(runs)

    def annotate(client, sheet, text, spans):
        seen.append((sheet.id, spans))
        return w.Annotated(queue.pop(0), [], {**USAGE, "calls": 2})

    def kind_step(client, head, text, layout, marks, new):
        kind_calls.append({"head": head, "layout": layout, "marks": marks, "spans": new})
        return (runs[0] if again is None else again), Counter(USAGE, calls=1)

    monkeypatch.setattr(w, "annotate", annotate)
    monkeypatch.setattr(w, "kind_step", kind_step)
    monkeypatch.setattr(w.anthropic, "Anthropic", lambda max_retries: None)
    return seen, kind_calls


def test_the_gate_runs_annotate_twice_and_the_kind_step_once_more_on_the_spans_of_the_first_run(monkeypatch, tmp_path):
    """Task 4 of round 5: per document two full runs, then a second kind call on the spans of run 1 (the first kind call is the one of run 1)."""
    asthma, nurse = {span_of(TEXT, "asthma", "HEALTH_CONDITION"): "diagnosis_or_condition"}, {span_of(TEXT, "nurse", "OCCUPATION"): "occupation_or_job_title"}
    seen, kind_calls = gate_run(monkeypatch, [asthma | nurse, asthma])
    meta = {"label_space": LABEL_SPACE, "span_types": ["person_full_name"], "span_sources": ["sheet"], "document_type": "health_discharge_summary"}
    doc = Doc("s1", "wide", "en", TEXT, [Span(0, 11, "PERSON_NAME")], meta)
    report, rows = w.gate([doc], {"s1": SHEET}, 1, tmp_path / "rows.jsonl")
    assert seen == [("s1", GIVEN), ("s1", GIVEN)]
    # the second kind call: the spans of run 1 with the names of their families, the given spans as marks, the head and the layout of the pass
    assert len(kind_calls) == 1 and kind_calls[0]["spans"] == [span_of(TEXT, "nurse", "OCCUPATION"), span_of(TEXT, "asthma", "HEALTH")]
    assert kind_calls[0]["marks"] == GIVEN and kind_calls[0]["head"] == w.head_of(SHEET) and kind_calls[0]["layout"] == taxonomy.DOCUMENT["health_discharge_summary"].layout
    assert list(report["classes"]) == list(w.ANNOTATED) and list(report["families"]) == list(w.FIND_CLASSES)
    assert report["families"]["HEALTH"]["f1"] == 1.0 and report["families"]["OCCUPATION"]["f1"] == 0.0 and report["families_below_gate"] == ["OCCUPATION"]
    assert report["tokens_per_run"] == {**USAGE, "calls": 2.0} and report["tokens_of_the_second_kind_call"] == {**USAGE, "calls": 1.0} and report["rejected"] == {}
    assert len(rows[0]["runs"]) == 2 and [span["label"] for span in rows[0]["kinds_again"]] == ["OCCUPATION", "HEALTH_CONDITION"]
    assert report["prompt_sha256"] and report["kind_prompt_sha"] == w.wide_kind_model.PROMPT_SHA


LOG = "2024-03-12 09:14:07 INFO Anna Keller, nurse, has asthma and diabetes, takes metformin, was sad"


def gate_doc() -> Doc:
    """An accepted document: a name (closed class) and three health values of the sheet, an OCCUPATION span of the pass and a time stamp of code.
    Every span has an entity type (decision D36); the source says which spans the sheet gave."""
    spans = [span_of(LOG, "Anna Keller", "PERSON_NAME"), span_of(LOG, "asthma", "HEALTH_CONDITION"), span_of(LOG, "diabetes", "HEALTH_CONDITION"),
             span_of(LOG, "metformin", "MEDICATION"), span_of(LOG, "nurse", "OCCUPATION"), span_of(LOG, "2024-03-12 09:14:07", "TIMESTAMP")]
    types = {"PERSON_NAME": "person_full_name", "HEALTH_CONDITION": "diagnosis_or_condition", "MEDICATION": "medication_name", "OCCUPATION": "occupation_or_job_title",
             "TIMESTAMP": "datetime_timestamp"}
    sources = {"PERSON_NAME": "sheet", "HEALTH_CONDITION": "sheet", "MEDICATION": "sheet", "OCCUPATION": "annotator", "TIMESTAMP": "annotator"}
    meta = {"label_space": LABEL_SPACE, "span_types": [types[span.label] for span in sorted(spans)], "span_sources": [sources[span.label] for span in sorted(spans)]}
    return Doc("s1", "wide", "en", LOG, spans, meta)


STAMP = {span_of(LOG, "2024-03-12 09:14:07", "TIMESTAMP"): "datetime_timestamp"}


def typed(values: dict[str, str]) -> dict[Span, str]:
    """The spans of a stand-in run in reading order: value -> class. The entity type is the first one of the class."""
    spans = sorted(span_of(LOG, value, name) for value, name in values.items())
    return STAMP | {span: taxonomy.entity_types_of(span.label)[0].id for span in spans}


def test_the_gate_hides_the_sheet_spans_of_the_annotated_classes_and_counts_how_many_the_pass_finds(monkeypatch, tmp_path):
    """The gate of round 1 gave the sheet spans to the pass: 11 of the 18 classes had under 5 spans of the model in 102 documents."""
    doc = gate_doc()
    hidden = [span_of(LOG, "asthma", "HEALTH_CONDITION"), span_of(LOG, "diabetes", "HEALTH_CONDITION"), span_of(LOG, "metformin", "MEDICATION")]
    assert w.gate_spans(doc) == ([span_of(LOG, "Anna Keller", "PERSON_NAME")], hidden)
    assert w.to_decide(doc, SHEET) == {"HEALTH_CONDITION": 2, "MEDICATION": 1, "OCCUPATION": 1}  # the time stamp is labelled by code: the model does not decide it
    seen, _ = gate_run(monkeypatch, [typed({"asthma and diabetes": "HEALTH_CONDITION", "metformin": "MEDICATION"}),
                                     typed({"asthma": "HEALTH_CONDITION", "diabetes": "HEALTH_CONDITION", "metformin": "MEDICATION"})])
    report, rows = w.gate([doc], {"s1": SHEET}, 1, tmp_path / "rows.jsonl")
    assert seen == [("s1", [span_of(LOG, "Anna Keller", "PERSON_NAME")])] * 2  # no health span of the sheet is given
    health = report["families"]["HEALTH"]
    assert (health["spans_a"], health["spans_b"], health["both"]) == (2, 3, 1)  # run a: one span over two values
    assert (health["sheet_spans"], health["sheet_found"], health["sheet_touched"]) == (3, 1, 3)
    # the code date is in both runs by construction; it is left out by its place (code marks it as DATE, the kind step makes it a TIMESTAMP)
    assert report["families"]["DATE"]["f1"] is None and report["classes"]["TIMESTAMP"]["spans"] == 0 and report["code_date_spans"] == 1
    assert [text for _, text in strings(LOG, [Span(**span) for span in rows[0]["hidden"]])] == ["asthma", "diabetes", "metformin"]


def test_the_gate_reports_the_find_steps_per_family_and_the_kind_step_per_class(monkeypatch, tmp_path):
    """Task 4 of round 5. Per v2 class the gate of wave 1 mixed the find steps and the kind step: two runs that find the same span and type it
    in two ways did not agree. Now the families carry the agreement of the find steps (as the gates of rounds 2 to 4 did per v1 class), and each
    class carries the numbers of the kind step: precision and recall on the hidden sheet spans that run 1 found, and the agreement of two kind
    calls on the spans of run 1."""
    first = typed({"nurse": "OCCUPATION", "asthma": "HEALTH_CONDITION", "diabetes": "MENTAL_HEALTH", "metformin": "MEDICATION", "sad": "MENTAL_HEALTH"})
    second = typed({"nurse": "OCCUPATION", "asthma": "MEDICATION", "diabetes": "HEALTH_CONDITION", "metformin": "MEDICATION"})  # the same health spans but one, other kinds
    again = typed({"nurse": "OCCUPATION", "asthma": "HEALTH_CONDITION", "diabetes": "HEALTH_CONDITION", "metformin": "MEDICATION", "sad": "MENTAL_HEALTH"})
    gate_run(monkeypatch, [first, second], again)
    report, _ = w.gate([gate_doc()], {"s1": SHEET}, 1, tmp_path / "rows.jsonl")
    by_class, by_family = report["classes"], report["families"]
    # find steps: the kind does not count
    health = by_family["HEALTH"]
    assert (health["spans_a"], health["spans_b"], health["both"], health["f1"]) == (4, 3, 3, 0.8571)
    assert (health["sheet_spans"], health["sheet_found"], health["sheet_touched"]) == (3, 3, 3)  # found with the name of the family, whatever the kind
    assert by_family["OCCUPATION"]["f1"] == 1.0 and by_family["DATE"]["f1"] is None and report["families_below_gate"] == []
    # kind step: one entry per annotated class
    assert list(by_class) == list(w.ANNOTATED)
    assert by_class["HEALTH_CONDITION"] == {
        "spans": 1, "spans_of_the_second_kind_call": 2, "same_in_both_kind_calls": 1, "kind_agreement": 0.6667,
        "sheet_spans": 2, "n": 2, "kind_given": 1, "kind_right": 1, "kind_precision": 1.0, "kind_recall": 0.5}
    assert by_class["MENTAL_HEALTH"] == {
        "spans": 2, "spans_of_the_second_kind_call": 1, "same_in_both_kind_calls": 1, "kind_agreement": 0.6667,
        "sheet_spans": 0, "n": 0, "kind_given": 1, "kind_right": 0, "kind_precision": 0.0, "kind_recall": None}  # a planted diabetes got this class
    assert by_class["MEDICATION"] == {
        "spans": 1, "spans_of_the_second_kind_call": 1, "same_in_both_kind_calls": 1, "kind_agreement": 1.0,
        "sheet_spans": 1, "n": 1, "kind_given": 1, "kind_right": 1, "kind_precision": 1.0, "kind_recall": 1.0}
    assert by_class["OCCUPATION"]["kind_agreement"] == 1.0 and by_class["OCCUPATION"]["kind_precision"] is None  # no planted span of the class
    # a class without spans has None, not 0
    assert by_class["GENETIC_DATA"] == {
        "spans": 0, "spans_of_the_second_kind_call": 0, "same_in_both_kind_calls": 0, "kind_agreement": None,
        "sheet_spans": 0, "n": 0, "kind_given": 0, "kind_right": 0, "kind_precision": None, "kind_recall": None}
    for numbers in by_class.values():
        assert {"kind_precision", "kind_recall", "kind_agreement", "n"} <= set(numbers)
    assert report["closed_class_spans"] == 0


def test_a_planted_span_that_the_find_steps_cut_in_another_way_is_no_case_of_the_kind_step(monkeypatch, tmp_path):
    """The kind numbers stand on the planted spans that run 1 found with the same ends and the name of their family (n); the others are a
    miss of the find steps, which "sheet_found" of the family counts."""
    gate_run(monkeypatch, [typed({"asthma and diabetes": "HEALTH_CONDITION", "metformin": "OCCUPATION"})] * 2)
    report, _ = w.gate([gate_doc()], {"s1": SHEET}, 1, tmp_path / "rows.jsonl")
    condition, medication = report["classes"]["HEALTH_CONDITION"], report["classes"]["MEDICATION"]
    assert (condition["sheet_spans"], condition["n"], condition["kind_recall"], condition["kind_precision"]) == (2, 0, None, None)
    assert (medication["sheet_spans"], medication["n"], medication["kind_recall"]) == (1, 0, None)  # found as a span of another family: no kind case


def test_the_gate_counts_the_spans_that_the_kind_step_gives_a_closed_class(monkeypatch, tmp_path):
    """Decision D33.3: wide_write.generate rejects a document where the pass gives a span the closed class MEDICAL_CODE. The gate counts them."""
    code = {span_of(LOG, "asthma", "MEDICAL_CODE"): "diagnosis_code"}
    gate_run(monkeypatch, [STAMP | code, STAMP | code])
    report, _ = w.gate([gate_doc()], {"s1": SHEET}, 1, tmp_path / "rows.jsonl")
    assert report["closed_class_spans"] == 1 and "MEDICAL_CODE" not in report["classes"]
    assert report["classes"]["HEALTH_CONDITION"]["n"] == 1 and report["classes"]["HEALTH_CONDITION"]["kind_recall"] == 0.0


def test_a_document_that_one_of_the_gate_calls_rejects_is_left_out_with_its_reason(monkeypatch, tmp_path):
    seen, _ = gate_run(monkeypatch, [typed({"asthma": "HEALTH_CONDITION"})] * 2)

    def kind_step(client, head, text, layout, marks, new):
        raise w.NotPlaced("kinds not placed: span 1 has no type", {**USAGE, "calls": 2})

    monkeypatch.setattr(w, "kind_step", kind_step)
    report, rows = w.gate([gate_doc()], {"s1": SHEET}, 1, tmp_path / "rows.jsonl")
    assert report["rejected"] == {"s1": "kinds not placed: span 1 has no type"} and report["documents"] == 1 and report["tokens_per_run"] == {}
    assert report["classes"]["HEALTH_CONDITION"]["kind_recall"] is None and report["families"]["HEALTH"]["f1"] is None


def test_the_gate_writes_each_row_when_it_is_done_and_a_second_run_goes_on_from_the_file(monkeypatch, tmp_path):
    """Fix round of wave 2. The rows were written after all documents: an error that is no Rejected (an API error after its retries, the
    ValueError of kind_step) stopped the gate and lost the calls of every document."""
    first, second = gate_doc(), gate_doc()
    second.id = "s2"
    sheets = {"s1": SHEET, "s2": WideSheet(**{**vars(SHEET), "id": "s2"})}
    rows_path, run = tmp_path / "gate.spans.jsonl", typed({"asthma": "HEALTH_CONDITION"})
    gate_run(monkeypatch, [run, run])
    answer = w.annotate

    def annotate(client, sheet, text, spans):
        if sheet.id == "s2":
            raise RuntimeError("API error after 6 retries")
        return answer(client, sheet, text, spans)

    monkeypatch.setattr(w, "annotate", annotate)
    with pytest.raises(RuntimeError, match="API error"):
        w.gate([first, second], sheets, 1, rows_path)
    assert [json.loads(line)["id"] for line in rows_path.read_text().splitlines()] == ["s1"]  # the row of the finished document is on disk
    seen, kind_calls = gate_run(monkeypatch, [run, run])
    report, rows = w.gate([first, second], sheets, 1, rows_path)
    assert [sheet_id for sheet_id, _ in seen] == ["s2", "s2"] and len(kind_calls) == 1  # no call for the document of the file
    assert [row["id"] for row in rows] == ["s1", "s2"] and report["documents"] == 2 and report["families"]["HEALTH"]["spans_a"] == 2
    assert [json.loads(line)["id"] for line in rows_path.read_text().splitlines()] == ["s1", "s2"]
    gate_run(monkeypatch, [])
    assert w.gate([first, second], sheets, 1, rows_path) == (report, rows)  # a third run makes no call and gives the same report


def test_the_gate_refuses_rows_of_another_prompt(monkeypatch, tmp_path):
    """A row is the answer of one find prompt and one kind prompt: the gate must not mix it with the rows of another prompt."""
    rows_path, run = tmp_path / "gate.spans.jsonl", typed({"asthma": "HEALTH_CONDITION"})
    gate_run(monkeypatch, [run, run])
    w.gate([gate_doc()], {"s1": SHEET}, 1, rows_path)
    monkeypatch.setattr(w, "SYSTEM", w.SYSTEM + " One more rule.")
    with pytest.raises(ValueError, match="another prompt"):
        w.gate([gate_doc()], {"s1": SHEET}, 1, rows_path)


def test_a_rejected_document_of_the_gate_is_written_too_and_not_asked_again(monkeypatch, tmp_path):
    gate_run(monkeypatch, [])

    def annotate(client, sheet, text, spans):
        raise w.NotPlaced("annotation not placed: no decision for the candidates ?1", {**USAGE, "calls": 2})

    monkeypatch.setattr(w, "annotate", annotate)
    rows_path = tmp_path / "gate.spans.jsonl"
    report, _ = w.gate([gate_doc()], {"s1": SHEET}, 1, rows_path)
    monkeypatch.setattr(w, "annotate", lambda *arguments: pytest.fail("the rejected document is in the file"))
    assert w.gate([gate_doc()], {"s1": SHEET}, 1, rows_path)[0] == report and list(report["rejected"]) == ["s1"]


def test_the_gate_command_writes_the_report_and_the_rows_and_a_second_start_makes_no_call(monkeypatch, tmp_path, capsys):
    """The command line of the gate (main): the rows go to <out>.spans.jsonl, and a second start with the same --out reads them."""
    write_jsonl(tmp_path / "set" / "docs.jsonl", [gate_doc()])
    write_sheets(tmp_path / "set" / "sheets.jsonl", [SHEET])
    out = tmp_path / "logs" / "set_gate.json"
    monkeypatch.setattr("sys.argv", ["wide_annotate", "gate", "--docs", str(tmp_path / "set" / "docs.jsonl"), "--spans", "30", "--out", str(out), "--workers", "1"])
    run = typed({"asthma": "HEALTH_CONDITION", "diabetes": "HEALTH_CONDITION", "metformin": "MEDICATION"})
    seen, _ = gate_run(monkeypatch, [run, run])
    w.main()
    report = json.loads(out.read_text())
    assert len(seen) == 2 and report["documents"] == 1 and report["families"]["HEALTH"]["sheet_found"] == 3 and report["docs"].endswith("docs.jsonl")
    rows = [json.loads(line) for line in (tmp_path / "logs" / "set_gate.spans.jsonl").read_text().splitlines()]
    assert [row["id"] for row in rows] == ["s1"] and rows[0]["prompt_sha256"] == report["prompt_sha256"] and len(rows[0]["runs"]) == 2
    seen, _ = gate_run(monkeypatch, [])
    w.main()
    assert seen == [] and json.loads(out.read_text()) == report
    assert json.loads(capsys.readouterr().out.split("\n{")[0])["documents"] == 1  # the report is printed too


def test_the_gate_sample_holds_the_asked_spans_of_each_class_where_the_set_has_them():
    counts = {f"d{number}": Counter(ORGANIZATION=3) for number in range(40)}
    counts |= {"r1": Counter(RELIGION=1, ORGANIZATION=1), "r2": Counter(RELIGION=2), "h1": Counter(HEALTH=6, AGE=2), "h2": Counter(HEALTH=1), "none": Counter()}
    sample = w.sample_by_class(counts, 5, random.Random(0))
    held = sum((counts[doc_id] for doc_id in sample), Counter())
    assert held["ORGANIZATION"] >= 5 and held["HEALTH"] >= 5 and held["RELIGION"] == 3 and held["AGE"] == 2  # the set has only 3 and 2
    assert {"r1", "r2", "h1"} <= set(sample) and "none" not in sample and "h2" not in sample and len(sample) == 5
    assert sample == w.sample_by_class(counts, 5, random.Random(0)) and len(set(sample)) == len(sample)


def test_scores_of_a_class_that_no_run_found_have_no_f1():
    assert w.scores(0, 0, 0) == {"spans_a": 0, "spans_b": 0, "both": 0, "precision": None, "recall": None, "f1": None}


def test_sheet_spans_are_the_spans_with_the_source_sheet():
    """Decision D36: every span of a v2 document has an entity type, so "has a type" no longer means "from the sheet"."""
    doc = Doc("d1", "wide", "en", TEXT, [Span(13, 18, "OCCUPATION"), Span(0, 11, "PERSON_NAME")],
              {"label_space": LABEL_SPACE, "span_types": ["person_full_name", "job_title"], "span_sources": ["sheet", "annotator"], "document_type": "health_discharge_summary"})
    assert w.sheet_spans(doc) == [Span(0, 11, "PERSON_NAME")]
    doc.meta["span_sources"] = ["sheet"]
    with pytest.raises(ValueError):  # one source per span
        w.sheet_spans(doc)
    doc.meta["span_sources"] = ["sheet", "annotator"]
    doc.meta["label_space"] = "v0"
    with pytest.raises(ValueError, match="label space"):
        w.sheet_spans(doc)
