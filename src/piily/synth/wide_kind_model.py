"""Kind step of the model: Claude Sonnet 5.5 gives an entity type to each span that code could not type.

    PYTHONPATH=src python -m piily.synth.wide_kind_model --docs data/synth/<v1 set>/docs.jsonl --out <dir> --workers 8

Label space v2 splits two find families into classes (HEALTH into 8, LOCATION into 3) and wants an entity type on every
span. The annotator finds a span with its family name (wide_annotate.FIND_CLASSES); the kind step then gives the type, and
the class of the span is the class of its type. The same step types the spans of the annotator pass in the old v1
documents (wide_remap, decision D38). The kind step adds no span, drops none and changes no end.

How it works:
- Code first: wide_kinds.code_kind types every date and every amount, the countries and regions of the gazetteer, the
  places right after a birth cue, the medical codes by their shape and the terms of the mental-health list. The model
  gets only what is left, so DATE and AMOUNT are no families of KIND_TYPES.
- One call per document (model_kinds). The document shows every span as a mark ⟦CLASS|value⟧; the spans to type are
  numbered, ⟦7:HEALTH|value⟧ (the mark form of the review step of wide_annotate). The answer gives one type per number.
- Code checks the answer (checked): every number has one type; the type is a type of the family of its span;
  place_of_birth has a word of a birth in its sentence, its field or its column header (has_birth_cue, a weak guard). A
  failed check asks once more with the reason, then the document fails (wide_annotate.NotPlaced with the tokens of both calls).
- The prompt is the text of this module alone: KINDS (per family the classes and their types, one line each) and RULES.
  It does not read taxonomy.py, so a change of a class text there does not change the kinds. The one outside part is
  wide_kinds.MENTAL_HEALTH_TERMS, the fixed list of decision D44 that code and model share. PROMPT_SHA is the hash of the
  prompt and of KIND_TYPES; each row of kinds.jsonl holds it and wide_remap refuses rows of two prompts. The prompt is
  frozen after build round 5, wave 1: the labels that pass the A/B test are then the labels of the final old documents.
- The command types a v1 set: per document code_kind for every span without a type, then one call for the rest. It
  appends one row per document to <out>/kinds.jsonl ({id, text_sha256, prompt_sha, types, usage}; `types` maps the index
  of a span in the sorted spans to the type that the model gave; a document without a call has an empty `types`), skips
  the ids that are there, writes the failures of the run to <out>/failed.jsonl (id, reason, usage) and ends with exit
  code 1 while a document of the run failed. A second run asks the failed documents again. The run also writes the text of
  its prompt to <out>/prompt_<first 12 characters of the hash>.txt.

What was measured (kind gate of round 5; one reader, not blind, who also wrote the rules; a doubtful span counts as wrong. The
files are in results/logs/v2_build/kinds: gate1/table.json, small1/table.json, loc2/table.json, hand_check.json, fix_round.json):
- Which prompt each run measured. The prompt prints wide_kinds.MENTAL_HEALTH_TERMS, so its hash changes with that list:
    b9dcfae1dc3b: the kind gate, 300 documents, two runs, 605 calls. Its text was not stored. That it had the rule text of
                  today and another term list is the word of the engineer; no file shows it. With the list of today, 2 spans
                  of the gate documents go to the model that code typed in the gate ("Antidepressivum", "tratamento
                  antidepressivo"), and the list moves no span the other way.
    270336bec3c6: the prompt of today (its text is stored: prompt_270336bec3c6.txt; FROZEN_PROMPT_SHA in
                  tests/test_joint_kinds.py). 116 documents picked by key words for the small classes, two runs, 233 calls.
                  A reviewer: 10 gate documents (10 calls) and 55 documents of the v2 generator, two runs.
    2faae29d8bf2: another rule text for the birth regions, 210 documents, two runs, 422 calls. Not kept (see below).
  So the 300-document gate measured an earlier prompt. The 10 gate documents typed again with the prompt of today gave the same
  class for 110 of 112 spans, against 1,663 of 1,665 between two runs of one prompt. Since the gate the code rules of wide_kinds
  changed too (a region of a birth, the types inside MENTAL_HEALTH), so code takes some spans that the model typed in the gate
  runs (fix_round.json). Before `wide_remap apply --kinds`, compare the rows of the full run on the 300 gate documents with
  run_a per class (results/logs/v2_build/kinds/compare_with_gate.py; no call).
- The kind gate, prompt b9dcfae1dc3b: 300 documents of train_wide_r2r3 (150 with a HEALTH span for the model, 150 with a
  LOCATION span, 25 per language), two runs: 1,665 spans typed by the model, the same class in both runs for 1,663 and the same
  type for 1,651; no document failed; 5 second calls; per document about 1,120 fresh input tokens, 13,200 cached input tokens
  and 120 output tokens. Agreement of the classes with 50 spans or more (the gate asks 90%): HEALTH_CONDITION 547 of 548,
  LOCATION 235 of 236, MEDICAL_PROCEDURE 131 of 131, MEDICATION 100 of 100. Right class among 30 read spans (the gate asks 27):
  HEALTH_CONDITION 29, MEDICATION 30, MEDICAL_PROCEDURE 29, MEDICAL_TEST_RESULT 30, LOCATION 30. Six classes have fewer than 30
  spans of the model in this pick, so the gate does not decide them: REGION_OR_COUNTRY 20 right of 22, MENTAL_HEALTH 16 of 17,
  SUBSTANCE_USE 14 of 14, PLACE_OF_BIRTH 3 of 3, GENETIC_DATA and MEDICAL_CODE no span.
- The 116 documents picked by key words, prompt 270336bec3c6 (a biased pick: it says nothing about how frequent an error is):
  996 of 1,000 spans with the same class in both runs. Right class among the read spans: SUBSTANCE_USE 30 of 30, MENTAL_HEALTH
  28 of 30, GENETIC_DATA 3 of 3, PLACE_OF_BIRTH 5 of 5, REGION_OR_COUNTRY 23 of 30.
- REGION_OR_COUNTRY fails the hand check (23 of 30; a reviewer read 25 other spans: 22 right). 6 of the 7 wrong spans are a
  region that the text gives as the place of a birth without the town ("né dans une commune du canton de [Vaud]"): the model
  gives region_or_state, the rule says place_of_birth. The other errors are a province below the first level (Hainaut) and an
  area without an administration (Mittelland). The one other rule text that the spec allows was tried on 210 documents, not on
  the 300 of the gate (rule_change.diff): of 18 birth regions it typed 8 as place_of_birth in its first run and 9 in its
  second, against 5 with the text of this module; it changed the class of 17 of 1,040 spans, 7 of them in the HEALTH family,
  whose rules it did not touch, and its two runs differed on 6 of 195 HEALTH spans (0 of 193 with the text of this module). It
  was not kept. The fix is in code: since the fix round wide_kinds.birth_place_cue reads a region after a birth cue as
  place_of_birth, before the model. Of the 9 spans judged wrong in the two picks, code types 6 as place_of_birth today
  (fix_round.json); 3 stay with the model (Fribourg as the region of a birth, Hainaut, Mittelland). The class needs a new read
  of 30 spans of the full run.
- Never read by hand: GENETIC_DATA beyond 3 spans, MEDICAL_CODE (code types the code shapes), PLACE_OF_BIRTH beyond 8 spans.
- Known noise of the labels, not fixed (the prompt is frozen): (1) a psychiatric symptom that the list does not name gets
  MENTAL_HEALTH in one document and HEALTH_CONDITION in another (thought disorder, anxious mood, a major cognitive deficit,
  impulsive personality traits; a reviewer judged 5 of 25 MENTAL_HEALTH spans doubtful). (2) A drug class inside a therapy
  phrase goes to MEDICATION or to MEDICAL_PROCEDURE ("tratamiento antibiótico", "reposición de potasio"; "reliever inhaler" a
  device, "salbutamol reliever" a drug). (3) Pathological gambling is on the MENTAL_HEALTH list; another addiction without a
  substance is not named and got HEALTH_CONDITION ("abuso di videogiochi", 2 of 2 runs).
- Second calls. Gate: 5 in 605 calls, no failed document. On 55 documents of the v2 generator (wide_pilot4, two runs, a
  reviewer): 3 documents (2 tables, 1 JSON) needed a second call in both runs and 1 of 110 runs failed. The cause: the model went
  on with numbers for marks that have none. The reason of the retry now says how far the numbers go; the effect of that text is
  not measured.
- The check of a place_of_birth answer (has_birth_cue) on the 337 birth places that the sheets of train_wide_r2r3 planted: it
  takes 335 (308 before the fix round; the 2 left have OCR or look-alike noise in the cue). It also takes 258 of 10,304 other
  planted places (a birth word for a date or for another place stands near them): it is a weak guard.
- So two runs of one prompt agree more than the labels are stable: read the agreement as an upper bound. Each change of the rule
  text or of the term list needs a new measure of every class.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import threading
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic

from ..types import Doc, Span, read_jsonl
from . import taxonomy, wide_kinds
from .write import LANGUAGES, USAGE_KEYS, Rejected, finished_answer

MODEL = "claude-sonnet-5-5"
EFFORT = "high"
V1 = "v1"  # label space of the documents that the command types

# Family -> its v2 classes -> (the class in one line, its entity types with one line each). The first type of a class is
# its general type: the model gives it when no other type of the class fits better. The types are those of the annotated
# classes of v1 and the 8 types that round 5 adds (tobacco_use, alcohol_use, drug_use, substance_use_treatment,
# addiction_or_dependence, psychotherapy_or_psychiatric_care, self_harm_or_suicidality, supranational_area).
KINDS: dict[str, dict[str, tuple[str, dict[str, str]]]] = {
    "HEALTH": {
        "HEALTH_CONDITION": ("a state of health of a person in words, and every health fact that no other class of the family takes", {
            "diagnosis_or_condition": "a diagnosis or a disease by name (type 2 diabetes; fracture du col du fémur; Bandscheibenvorfall; HIV positive); "
                                      "the general type of the class",
            "symptom_or_clinical_finding": "a symptom, a complaint or a finding of an examination in words (shortness of breath; Schwindel; fiebre; "
                                           "edemas maleolares; troponina elevada)",
            "disability_or_impairment": "a disability, an impairment, a degree of disability or a care level (wheelchair user; GdB 50; Pflegegrad 3; "
                                        "invalidità civile 75%; travailleur handicapé)",
            "pregnancy_or_reproductive_status": "pregnancy, birth, miscarriage, fertility or menopause of a person (pregnant, 31 weeks; enceinte; "
                                                "schwanger; embarazada; IVF)",
            "allergy_or_intolerance": "an allergy or an intolerance, and the allergen of an allergy statement (penicillin in 'allergic to penicillin'; "
                                      "arachides; Laktoseintoleranz; latex)",
            "cause_of_death": "the condition that the text gives as the cause of a death (Todesursache: Lungenembolie)",
        }),
        "MEDICATION": ("a drug or a drug class that a person takes, by brand or by substance, and its dose", {
            "medication_name": "a drug, a drug class or a product of a pharmacy by name, without a dose (metformin; Doliprane; Marcumar; statins; PrEP)",
            "medication_dose": "a dose or a frequency, alone or written together with the drug (metformin 850 mg twice daily; 1 g trois fois par jour; "
                               "1-0-1; 500 mg BID)",
        }),
        "MEDICAL_PROCEDURE": ("an act of care done on or planned for a person, and a device or an aid in words", {
            "procedure_or_surgery": "a surgery, an intervention, an anaesthesia, an examination or a test named without a value (appendectomy; IRM du "
                                    "genou; colonoscopia; Hüft-TEP; biopsia)",
            "therapy_or_care_service": "a therapy, a care service or the specialty that treats the person (dialysis; kinésithérapie; Chemotherapie; "
                                       "oxígeno suplementario; seen by oncology)",
            "medical_device_or_implant": "a device, an implant or an aid of a person in words (pacemaker; insulin pump; Hörgerät; prothèse de hanche)",
            "vaccination_status": "a vaccination or a vaccine of a person, with or without its status (MMR, 2 doses; non vacciné contre la grippe; "
                                  "COVID-19-Impfung 3/3)",
        }),
        "MEDICAL_TEST_RESULT": ("a test, a vital sign or a score with its value, and the blood type", {
            "lab_result_or_vital": "a laboratory value, a vital sign or a score with its number, or a blood type (HbA1c 8.1 %; TA 140/90; FC 88 lpm; "
                                   "BMI 31,4; PHQ-9: 19; Blutgruppe 0 positiv)",
        }),
        "GENETIC_DATA": ("a genetic characteristic of a person", {
            "genetic_finding": "a gene, a variant, a genotype, a chromosome finding, a carrier status or a genetic test (BRCA1 c.68_69delAG; rs429358 C/T; "
                               "trisomy 21; portatore sano; HLA-B27)",
        }),
        "MENTAL_HEALTH": ("a psychiatric or psychological condition or symptom, self-harm, psychotherapy or psychiatric care of a person", {
            "mental_health_condition": "a condition of the MENTAL_HEALTH list or a psychiatric symptom (depression; trouble bipolaire; Burn-out; "
                                       "trastorno de ansiedad; alucinações)",
            "psychotherapy_or_psychiatric_care": "psychotherapy, psychiatric or psychological treatment, a psychiatric admission (in psychotherapy since "
                                                 "2024; suivi psychiatrique; stationäre Psychiatrie)",
            "self_harm_or_suicidality": "self-harm, a suicide attempt or suicidal thoughts (Suizidgedanken; tentative de suicide; autolesiones)",
        }),
        "SUBSTANCE_USE": ("use of tobacco, alcohol or drugs by a person: status, amount, addiction, treatment", {
            "drug_use": "use of a drug, or of a substance that the text does not name: status, amount or frequency (cannabis at weekends; consumo de "
                        "cocaína; Drogenkonsum)",
            "tobacco_use": "smoking or other use of tobacco or nicotine: status, amount or frequency (smoker; ex-fumador; 20 cigarettes par jour; "
                           "Nichtraucherin)",
            "alcohol_use": "drinking: status, amount or frequency (two beers a day; consumo de alcohol ocasional; trinkt keinen Alkohol)",
            "addiction_or_dependence": "a dependence on, an addiction to or an abuse of alcohol, tobacco, a drug or a medicine, and a withdrawal state "
                                       "(alcohol dependence; Alkoholabhängigkeit; toxicomanie; abuso de sustancias)",
            "substance_use_treatment": "a treatment or a programme for it: withdrawal treatment, rehabilitation, substitution programme, course to stop "
                                       "smoking, self-help group (Entzug; cure de désintoxication; programa de metadona)",
        }),
        "MEDICAL_CODE": ("the code of a clinical coding system in the record of a person; the span is the code alone", {
            "diagnosis_code": "the code of a diagnosis (ICD-10 E11.9; CIM-10 F32.1; CID-10 J45; a SNOMED CT number)",
            "treatment_code": "the code of a drug, a procedure, a test or a billing group (ATC, PZN, CIP, NDC, OPS, CCAM, CPT, LOINC, DRG)",
        }),
    },
    "LOCATION": {
        "LOCATION": ("a place below the first-level region of a country, written without a street", {
            "city": "a town, a city, a village or a municipality (Lyon; Saint-Étienne; Porto Alegre); the general type of the class",
            "district_or_county": "a part of a town, or an area inside a country that is no first-level region: district, borough, quarter, county, "
                                  "French département, Italian or Spanish province, Landkreis (Cook County; Bezirk Neukölln; colonia Roma Norte; "
                                  "Haute-Savoie; Oberkärnten)",
            "named_place_or_facility": "a named place without staff: station, airport, port, park, square, bridge, monument, stadium, mountain, river, "
                                       "lake, sea, island (Gare du Nord; Flughafen Wien; Parque del Retiro; Appennino)",
        }),
        "REGION_OR_COUNTRY": ("a country, a first-level region of a country, or a larger area", {
            "country": "a country, by its name or by its code (Deutschland; Jamaïque; FRA; Scotland)",
            "region_or_state": "a first-level region of a country, by its name or by its code: US, Brazilian or Mexican state, Canadian or Argentine "
                               "province, German or Austrian Land, Swiss canton, French région, Italian regione, Spanish comunidad autónoma (Ohio; QC; "
                               "Sachsen; Vaud; Sardegna; Andalucía)",
            "supranational_area": "an area of several countries: a continent, the EU, the Schengen area, Benelux, Mercosur, Scandinavia, Latin America",
        }),
        "PLACE_OF_BIRTH": ("the place where a person was born, given with a birth cue", {
            "place_of_birth": "the town, the region or the country that the text gives as the place of birth of a person (born in Braga; né à Lille; "
                              "Geburtsort: Kassel)",
        }),
    },
    "AGE": {"AGE": ("the age of a person", {
        "age_in_years": "an age in years (42; 67 ans; 38-jährig)",
        "age_of_infant": "the age of a baby in days, weeks or months (6 weeks old; 14 mois)",
        "age_band": "an age as a band, a decade or a group (in her forties; 30-39; over 65)",
    })},
    "GENDER": {"GENDER": ("the sex or the gender of a person as a stated attribute", {
        "gender_or_sex": "the sex or the gender of a person (F; männlich; mujer; sesso: M)",
        "gender_identity": "a gender identity that the text states apart from the sex (non-binary; trans woman; transgénero)",
    })},
    "NATIONALITY": {"NATIONALITY": ("the nationality, the citizenship or the residence status of a person", {
        "nationality_or_citizenship": "a nationality or a citizenship (française; Italian citizen; österreichische Staatsbürgerschaft)",
        "immigration_status": "an immigration or residence status (asylum seeker; titre de séjour temporaire; permesso di soggiorno; refugiado)",
    })},
    "MARITAL_STATUS": {"MARITAL_STATUS": ("the civil status, the family composition or the legal capacity of a person", {
        "marital_status": "a marital or partnership status (married; divorcée; ledig; viudo; unione civile)",
        "family_composition": "single-parent status or a number of children or dependants (alleinerziehend; 2 enfants à charge; three dependants)",
        "legal_capacity_status": "a guardianship or a legal-capacity status (sous tutelle; unter Betreuung; amministrazione di sostegno)",
    })},
    "OCCUPATION": {"OCCUPATION": ("the work of a person", {
        "occupation_or_job_title": "an occupation, a job title or a function (nurse; Schreiner; directrice financière; avvocato)",
        "employment_status": "an employment status (unemployed; retraité; in Elternzeit; autónomo; part-time)",
        "employment_record_fact": "a fact of the personnel file: rating, warning, sanction, ground of dismissal (written warning; Abmahnung; licenciement "
                                  "pour faute grave)",
        "security_clearance_or_military_status": "a military, veteran or security-clearance status (veteran; Reservist; habilitation secret défense)",
    })},
    "EDUCATION": {"EDUCATION": ("the education of a person", {
        "degree_or_qualification": "a degree, a diploma, a school level or a field of study (BSc in Chemistry; baccalauréat; Meisterbrief; laurea magistrale)",
        "grade_or_mark": "a grade, a mark or a result of an exam (14/20; Note 2,3; GPA 3.6; 28/30)",
        "school_class_or_year": "the class or the year of a pupil or a student (Year 9; 4ème B; Klasse 7a; 2º de ESO)",
    })},
    "INCOME": {"INCOME": ("the money situation of a person", {
        "salary_or_income": "a salary, a wage, a pension or another income (3.200 € brutto; salaire net 2 150 €; annual income USD 54,000)",
        "balance_or_debt": "an account balance, a debt, a loan balance or arrears (saldo devedor R$ 12.400; Restschuld 84.300 €)",
        "credit_score": "a credit score or a rating of a person (FICO 712; SCHUFA-Score 97,5 %)",
        "benefit_received": "a social benefit that a person receives (Bürgergeld; RSA; housing benefit; reddito di cittadinanza)",
        "payment_default_status": "a payment default, an insolvency, an enforcement or a seizure against a person (Privatinsolvenz; fichage FICP; en mora)",
        "tax_or_asset_fact": "a taxable income, a tax due or refunded, or the assets of a person (revenu fiscal de référence 31 400 €; patrimonio 250.000 €)",
    })},
    "PHYSICAL_DESCRIPTION": {"PHYSICAL_DESCRIPTION": ("how a person looks", {
        "appearance_feature": "an eye or hair colour, a build, a scar, a tattoo or another visible feature (blue eyes; cicatrice au menton; schlank)",
        "height_or_weight": "the height or the weight of a person (1,78 m; 82 kg; 5 ft 9 in)",
    })},
    "ETHNICITY": {"ETHNICITY": ("the ethnic origin of a person", {
        "ethnic_origin": "an ethnic or racial origin in words (Roma; d'origine maghrébine; afrodescendiente; Black British)",
        "ethnicity_census_category": "the ethnicity category of an official form (White - Irish; Hispanic or Latino; pardo)",
        "language_spoken": "a native or home language stated as an attribute of a person (Muttersprache: Türkisch; langue maternelle: arabe)",
    })},
    "RELIGION": {"RELIGION": ("the religion or the belief of a person", {
        "religion_or_belief": "a religion, a confession or a belief in words (catholique; muslim; evangelisch; ateo)",
        "religion_admin_code": "the religion code of an administrative record (the church-tax marks rk, ev, VD; a code of a civil register)",
    })},
    "POLITICAL_OR_UNION": {"POLITICAL_OR_UNION": ("the political opinion or the union membership of a person", {
        "political_view_statement": "a stated political view or activity of a person (votes for the Greens; militante écologiste; monárquico)",
        "political_party_membership": "the membership of a party or a named party that a person belongs to or supports (SPD-Mitglied; adhérent LR)",
        "trade_union_membership": "the membership of a trade union or the union of a person (ver.di-Mitglied; délégué CGT; iscritto alla CGIL)",
    })},
    "SEXUAL_ORIENTATION": {"SEXUAL_ORIENTATION": ("the sexual orientation or the sex life of a person", {
        "sexual_orientation_term": "a sexual orientation in words (gay; lesbienne; bisexuell; heterosexual)",
        "sex_life_statement": "a stated fact about the sex life or the partners of a person (lives with his husband; plusieurs partenaires)",
    })},
    "CRIMINAL_RECORD": {"CRIMINAL_RECORD": ("an offence, a charge, a conviction or a sentence of a person", {
        "offence_or_charge": "an offence, a suspicion, a charge or a proceeding against a person, and the offence that a person suffered (Betrug; vol "
                             "à l'étalage; under investigation for fraud)",
        "conviction_or_sentence": "a conviction, a sentence, a measure or a criminal-record status (18 mois avec sursis; vorbestraft; libertad "
                                  "condicional; no criminal record)",
    })},
    "ORGANIZATION": {"ORGANIZATION": ("the proper name of a body with staff", {
        "company_name": "the name of a company, a shop, a hotel or a platform, and every body that no other type takes",
        "public_body_name": "the name of an authority, a ministry, a court, the police, a town administration or another public body",
        "medical_facility_name": "the name of a hospital, a clinic, a medical practice, a laboratory or a care service",
        "school_or_university_name": "the name of a school, a university, a nursery or a training centre",
        "bank_or_insurer_name": "the name of a bank, an insurer, a health insurance fund or a pension fund",
        "association_or_club_name": "the name of an association, a club, a foundation or a charity",
        "union_or_party_name": "the name of a trade union or a political party as an organisation",
        "religious_community_name": "the name of a parish, a church, a mosque, a congregation or another religious community",
        "care_or_custody_facility_name": "the name of a care home, a shelter, a prison or a detention centre",
        "professional_firm_name": "the name of a law firm, a notary office, a pharmacy, an accounting firm or an architect office",
    })},
}
KIND_TYPES: dict[str, tuple[str, ...]] = {family: tuple(kind for _, types in classes.values() for kind in types) for family, classes in KINDS.items()}
KIND_CLASS: dict[str, str] = {kind: name for classes in KINDS.values() for name, (_, types) in classes.items() for kind in types}

# The kind rules, one per line of the prompt. The steps of the HEALTH family are the order of decision D44; examples in the six languages.
RULES = (
    "Every numbered span gets exactly one type, and the type is a type of the family in its mark. The span is fixed: do not judge whether it "
    "should have a label and do not judge its ends. Decide from the words of the span first, then from the text around it.",
    "A family with one class (every family but HEALTH and LOCATION): give the type whose line fits the span. Give the first type of the class when "
    "no other type fits better.",
    "HEALTH family. The class follows the form of the words in the span, not the topic of the document. Go through the steps 1 to 9 in this "
    "order; the first step that fits decides. A fact that the text denies, suspects or puts in the past gets the type of the fact (sin fiebre: "
    "symptom_or_clinical_finding; Verdacht auf Pneumonie: diagnosis_or_condition; ex-fumador: tobacco_use).",
    "HEALTH step 1. The span is only a code of a clinical coding system: diagnosis_code for the code of a diagnosis (ICD-10, CIM-10, CID-10, SNOMED "
    "CT), treatment_code for the code of a drug, a procedure, a test or a billing group (ATC, PZN, CIP, NDC, OPS, CCAM, CPT, LOINC, DRG). A span "
    "that holds words and a code goes on to the next steps.",
    "HEALTH step 2. The span is the allergen of an allergy or intolerance statement, or it names an allergy or an intolerance: "
    "allergy_or_intolerance, also when the allergen is a drug (allergic to penicillin: penicillin; Allergies: latex; allergie aux arachides; "
    "Laktoseintoleranz; alergias medicamentosas). The reaction (urticaria, anaphylaxis) goes on to the next steps.",
    "HEALTH step 3. The span is or holds a drug name, a drug class or a dose: medication_dose when it holds a dose or a frequency (metformin 850 mg "
    "twice daily; 1-0-1; quinhentos miligramas de 6 em 6 horas), else medication_name (dipirona; Marcumar; statins). Methadone, buprenorphine and "
    "nicotine patches by name are medication_name; a programme with them and the use of a substance are step 6. A therapy word is no drug "
    "name, also when it is built on a drug class (antibioterapia; Chemotherapie; anticoagulation; oxigenoterapia), and a vaccine is no drug "
    "here: both are step 8.",
    "HEALTH step 4. The span holds a measured value: a laboratory test, a vital sign or a score with its number, or a blood type: "
    "lab_result_or_vital (TA 110/70; HF 128; SpO2 97 %; HbA1c 8.1 %; PHQ-9: 19; groupe sanguin A+). A test that the span names without a value is "
    "step 8. A result in words (troponina elevada; leucocitosis; apirético; glicemia normale) and a sign that is positive or negative, also with "
    "its side or its angle (Lasègue positivo a 45 gradi), hold no measured value: they go on to the next steps.",
    "HEALTH step 5. The span holds a gene, a variant, a genotype, a chromosome or karyotype finding, a carrier or predisposition status, an HLA "
    "type, or the words genetic test: genetic_finding. A hereditary disease named as a diagnosis (cystic fibrosis; Down-Syndrom) and a disease in "
    "the family history go on to the next steps.",
    "HEALTH step 6. The span states use of tobacco, alcohol or drugs by a person. A status, an amount or a frequency: tobacco_use (smoker; "
    "ex-fumador; 20 cigarettes par jour; Nichtraucherin), alcohol_use (two beers a day; niega consumo de alcohol; gelegentlich Alkohol) or drug_use "
    "(cannabis occasionnel; uso di cocaina; consumo de sustancias). A dependence, an addiction, an abuse or a withdrawal state: "
    "addiction_or_dependence (alcohol dependence; alcohol misuse; Alkoholabhängigkeit; toxicomanie; tabagismo; síndrome de abstinencia). A "
    "withdrawal treatment, a rehabilitation, a substitution programme, a course to stop smoking or a self-help group for it: "
    "substance_use_treatment. A disease that the substance caused (alcoholic cirrhosis) and an addiction without a substance (gambling) go on to "
    "the next steps.",
    "HEALTH step 7. The span names a condition of the MENTAL_HEALTH list below, in any word form, or one of these psychiatric symptoms: "
    "hallucinations, delusions, paranoia, mania, a panic attack, obsessions or compulsions, depressed mood (idées délirantes; attaque de panique; "
    "humor deprimido; Wahnvorstellungen): mental_health_condition. Self-harm, a suicide attempt or suicidal thoughts: self_harm_or_suicidality. "
    "Psychotherapy, psychiatric or psychological treatment or a psychiatric admission: psychotherapy_or_psychiatric_care.",
    "The MENTAL_HEALTH list is fixed. On it: depression, anxiety disorder, panic, phobia, bipolar disorder, schizophrenia, psychosis, "
    "post-traumatic stress, obsessive-compulsive disorder, eating disorders, personality disorders, dementia, ADHD, autism spectrum, dyslexia and "
    "other learning disorders, intellectual disability, burnout, pathological gambling. Not on it, so step 8 or 9: Alzheimer's disease and "
    "Parkinson's disease (diagnosis_or_condition), and, as symptom_or_clinical_finding: insomnia and other sleep problems, memory or "
    "concentration problems without the word dementia, agitation, fast speech, crying, irritability, pain, and an everyday mood word (stressed, "
    "sad, nervous, tired, worried). The words of the span decide, also in a psychiatric report.",
    "HEALTH step 8. The span names an act of care done on or planned for the person, or a device: procedure_or_surgery for a surgery, an "
    "intervention, an anaesthesia, an examination or a test named without a value (appendectomy; IRM du genou; Intubationsnarkose; Creatinina as "
    "the name of a test); therapy_or_care_service for a therapy, a care service or the specialty that treats the person (dialysis; kinésithérapie; "
    "Chemotherapie; supplemental oxygen; terapia da fala; seen by oncology); vaccination_status for a vaccination or a vaccine; "
    "medical_device_or_implant for a device, an implant or an aid in words (pacemaker; Hörgerät; cateter duplo J).",
    "HEALTH step 9. Every other health fact is of the class HEALTH_CONDITION: symptom_or_clinical_finding for a symptom, a complaint, a finding of "
    "an examination or a result in words (chest pain; dolore; soplos; équimose étendue; erhöhte Paraproteinkonzentration); "
    "disability_or_impairment for a disability, an impairment, a degree of disability or a care level; pregnancy_or_reproductive_status; "
    "cause_of_death where the text gives the condition as the cause of a death; diagnosis_or_condition for a diagnosis or a disease by name "
    "(cáncer de mama; ischaemic heart disease; hérnia parastomal) and for all that is left, such as a sick leave or a health status without a "
    "name.",
    "LOCATION family, step 1: place_of_birth, only when the text gives this place as the place where a person was born, with a birth cue in the "
    "same sentence, in the name of the same field or in the header of the same column (born in; né à; lieu de naissance; geboren in; Geburtsort; "
    "nacido en; lugar de nacimiento; natural de; nato a; luogo di nascita; nascido em; naturalidade; local de nascimento). A town, a region and a "
    "country can each be a place of birth, also when the text names only the region or the country of the birth (born in Linz, Austria: both; "
    "nascida no interior de Minas Gerais; né dans le canton de Vaud). A place where the person lives, works, studies or comes from is no "
    "place of birth, also when the same sentence gives a birth date.",
    "LOCATION family, step 2: country for a country; region_or_state for a first-level region of a country; supranational_area for an area of "
    "several countries. A code gets the type of what it stands for: IT or FRA for a country is country; QC, VD, RM, SP or BY for a state, a "
    "province or a region is region_or_state; the code of an airport (MIA) is named_place_or_facility.",
    "LOCATION family, step 3: a name that is both a town and a region or a country (Berlin, Hamburg, Bremen, Wien, Genève, Zürich, Luxembourg, "
    "New York, Madrid, São Paulo, Rio de Janeiro, Buenos Aires, Québec) is region_or_state or country only where the text marks the region or "
    "the country (Land Berlin; canton de Genève; State of New York; provincia de Buenos Aires; the value of a field for the state, the region or "
    "the country). At every other place it is city.",
    "LOCATION family, step 4: every other place is of the class LOCATION: city for a town, a city, a village or a municipality; "
    "district_or_county for a part of a town and for an area inside a country that is no first-level region (a French département, an Italian "
    "or Spanish province, a county, a Landkreis, a historical or tourist area); named_place_or_facility for a named place without staff "
    "(station, airport, port, park, square, bridge, monument, stadium, mountain, river, lake, sea, island).",
)

KIND_ENTRY = {
    "type": "object",
    "properties": {"number": {"type": "integer"}, "type": {"type": "string", "enum": [kind for types in KIND_TYPES.values() for kind in types]}},
    "required": ["number", "type"], "additionalProperties": False,
}
SCHEMA = {"type": "object", "properties": {"kinds": {"type": "array", "items": KIND_ENTRY}}, "required": ["kinds"], "additionalProperties": False}

# A word of a birth, in the six languages, in running text and in the name of a field or a column ("born", "née", "Geburtsort",
# "birthPlace", "lugar_nacimiento", "Lugar nac.", "nato", "naturale di", "naturalidade"). It is wider than the birth-place cue of
# code (wide_kinds.BIRTH_PLACE_CUE) on purpose: see has_birth_cue. birth_word adds the cue of code, so its forms ("native of",
# "natural de" but not "gas natural de") do not stand here again. "ne" without its accent is the French negation; a birthday is
# no birth.
BIRTH_WORD = re.compile(
    r"birth(?!day)|naissance|geburt(?!stag)|gebürtig|geboren|nacimiento|nascita|nascimento|naturalidade"
    r"|(?<![^\W\d_])(?:born|née?s?|né\(e\)|geb\.|nacid[oa]s?|nació|natural(?:es|e|i) d[eoai]|nat[oaie]|nasceu|nascid[oa]s?"
    r"|(?:lugar|ciudad|municipio|localidad|departamento|provincia|estado|pa[ií]s) (?:de )?nac\.)(?![^\W\d_])",
    re.IGNORECASE,
)
FORM_MARKS = " \t\"'<>|[](){}*-–,;."  # what a form puts around a value that stands alone in its line: | Linz |, [ Linz ], - Linz
# The end of a sentence inside a line: a full stop, a question mark or an exclamation mark after a letter, a year or a closing
# bracket or quote, then white space and a capital letter. The dot of a day ("12. Mai") and a row of dots end no sentence.
SENTENCE_END = re.compile(r"(?:(?<=[^\W\d_])|(?<=\d{3})|(?<=[)\]\"”»]))[.!?…]\s+(?=[A-ZÀ-ÖØ-Þ])")
CELL_BREAKS = ("|", "\t", ";", ",")  # what parts the cells of a row, in the order in which a row is tested for them


def family_text(family: str) -> str:
    """One family of the prompt: its classes with one line each, and under each class its types with one line each."""
    lines = [f"Family {family}"]
    for name, (line, types) in KINDS[family].items():
        lines.append(f"  {name}: {line}")
        lines += [f"    - {kind}: {text}" for kind, text in types.items()]
    return "\n".join(lines)


def system_prompt() -> str:
    """The families with their classes and types, the kind rules, the mental-health terms of wide_kinds and the form of the answer."""
    terms = "".join(f"  {lang}: {'; '.join(wide_kinds.MENTAL_HEALTH_TERMS[lang])}\n" for lang in LANGUAGES)
    return (
        "You give a kind to spans in documents. The spans are found and labelled already: each numbered span has the name of its family, and you "
        "choose its entity type. The class of a span follows from its type. The labels train a tool that detects personal data in text. Every "
        "document is fictional.\n\n"
        "FAMILIES, CLASSES AND TYPES\n"
        "A family holds one class or several. Each class has one line that says what it is, then its entity types with one line each and short "
        "examples in several languages. The first type of a class is its general type.\n\n"
        + "\n\n".join(family_text(family) for family in KINDS) + "\n\n"
        "RULES\n" + "".join(f"- {rule}\n" for rule in RULES) + "\n"
        "TERMS OF THE MENTAL_HEALTH LIST\n"
        "The terms that code looks for, per language; a star stands for any letters. A span with another word form or another name of the same "
        "condition is on the list too.\n"
        f"{terms}\n"
        "DOCUMENT AND ANSWER\n"
        "- The message gives the language and the kind of the document, then the document. Every span of the document is a mark. ⟦CLASS|value⟧ is "
        "a span that has its label: you give it no type; read it as a part of the text. ⟦7:HEALTH|value⟧ is a numbered span: its number, the name "
        "of its family, its value.\n"
        "- Answer with \"kinds\": one entry for each numbered span, with its number and its type. Give every number once.\n"
    )


def prompt_sha(system: str) -> str:
    """SHA-256 of a system prompt and of KIND_TYPES."""
    return hashlib.sha256((system + json.dumps(KIND_TYPES, sort_keys=True)).encode()).hexdigest()


SYSTEM = system_prompt()
PROMPT_SHA = prompt_sha(SYSTEM)


def ask(client: anthropic.Anthropic, prompt: str, max_tokens: int) -> tuple[dict | None, dict]:
    """One kind call, in the form of wide_annotate.ask: thinking, effort "high", and the system prompt of this module in the prompt
    cache, because it is the same for every document. The answer is the finished answer of the response (write.finished_answer):
    None when the model stopped at the token limit inside its answer.

    input_tokens counts only the tokens that were not read from or written to the cache.
    """
    response = client.messages.create(
        model=MODEL, max_tokens=max_tokens, system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": prompt}], thinking={"type": "adaptive"},
        output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
    )
    usage = {key: getattr(response.usage, key) or 0 for key in USAGE_KEYS}
    text = finished_answer(response)
    return (None if text is None else json.loads(text)), usage


def cells(row: str, mark: str) -> list[str]:
    """The cells of one row. In a row with commas or semicolons (CSV), a break inside double quotes parts no cell."""
    parts, quoted, start = [], False, 0
    for index, character in enumerate(row):
        if character == '"' and mark in ",;":
            quoted = not quoted
        elif character == mark and not quoted:
            parts.append(row[start:index])
            start = index + 1
    return [*parts, row[start:]]


def birth_word(part: str) -> bool:
    """True if a part of a text holds a word of a birth: a word of BIRTH_WORD or a birth-place cue of code (wide_kinds)."""
    return bool(BIRTH_WORD.search(part) or wide_kinds.BIRTH_PLACE_CUE.search(wide_kinds.KEY_PARTS.sub(" ", part)))


def has_birth_cue(text: str, span: Span) -> bool:
    """True if a word of a birth stands in the sentence, the field or the column header of the span.

    The sentence is the part of the line of the span between two sentence ends. The field is that line, the line above it when
    the span is alone in its line (a form with the name of a field above its value, also with form marks around the value), and
    the lines above with less indent (the keys around a value in YAML, JSON or XML). The column is the cell at the place of the
    span in the rows right above it.

    This is a weak guard of a place_of_birth answer, not the rule of the class. It stops an answer for a place with no word of a
    birth around it. It takes every place that code calls a place of birth or leaves to the model with a cue (birth_word holds
    the cue of wide_kinds), and more: a sentence with a birth verb or a birth date and a second place ("Geburtsdatum: 12.05.1980,
    wohnhaft in Graz"), and a line under a key with less indent. A strict test would refuse right answers ("Naissance : le 3 mars
    1980 à Lille", "Geburtsdatum/-ort: 12.05.1980, Graz"), and a refused right answer becomes a wrong label or a failed
    document. Which place of such a sentence is the birth place is the work of the model (LOCATION family, step 1).
    """
    line_start = text.rfind("\n", 0, span.start) + 1
    line = text[line_start:].partition("\n")[0]
    start, end = span.start - line_start, span.end - line_start
    above = text[:line_start].split("\n")[:-1]
    before = max((match.end() for match in SENTENCE_END.finditer(line) if match.end() <= start), default=0)
    after = min((match.start() + 1 for match in SENTENCE_END.finditer(line) if match.start() >= end), default=len(line))
    if birth_word(line[before:after]):
        return True
    alone = not line[:start].strip(FORM_MARKS) and not line[end:].strip(FORM_MARKS)
    if alone and birth_word(next((other for other in reversed(above) if other.strip()), "")):
        return True
    indent = len(line) - len(line.lstrip())
    for other in reversed(above):
        if other.strip() and len(other) - len(other.lstrip()) < indent:
            indent = len(other) - len(other.lstrip())
            if birth_word(other):
                return True
    mark = next((mark for mark in CELL_BREAKS if mark in line), None)
    if mark is not None:
        column = len(cells(line[:start], mark)) - 1
        for other in reversed(above):
            if mark not in other:
                break
            header = cells(other, mark)
            if column < len(header) and birth_word(header[column]):
                return True
    return False


def checked(entries: list[dict], text: str, spans: list[Span]) -> tuple[dict[Span, str], list[str]]:
    """The type of each span by an answer, and what is wrong with the answer. The entry with the number n speaks of spans[n - 1].

    Problems: a number that no span has, a span without a type, a span with two types, a type of another family, and
    place_of_birth without a birth cue (has_birth_cue). On tables and JSON the model sometimes goes on with numbers for marks
    that have none; the reason of that problem says how far the numbers go.
    """
    given: dict[int, set[str]] = defaultdict(set)
    for entry in entries:
        given[entry["number"]].add(entry["type"])
    unknown = sorted(number for number in given if not 1 <= number <= len(spans))
    missing = [number for number in range(1, len(spans) + 1) if number not in given]
    problems = [f"no span has the numbers {', '.join(map(str, unknown))}: the numbers of the document go from 1 to {len(spans)}, and a mark "
                "without a number gets no entry"] if unknown else []
    problems += [f"no type for the spans {', '.join(map(str, missing))}"] if missing else []
    kinds: dict[Span, str] = {}
    for number, span in enumerate(spans, 1):
        types = sorted(given.get(number, ()))
        if len(types) > 1:
            problems.append(f"span {number} has the types {', '.join(types)}: give one")
        elif types and types[0] not in KIND_TYPES[span.label]:
            problems.append(f"span {number}: {types[0]} is no type of the family {span.label}")
        elif types == ["place_of_birth"] and not has_birth_cue(text, span):
            problems.append(f"span {number}: place_of_birth without a birth cue in its sentence, its field or its column header")
        elif types:
            kinds[span] = types[0]
    return kinds, problems


def model_kinds(client: anthropic.Anthropic, head: str, text: str, marks: list[Span], spans: list[Span]) -> tuple[dict[Span, str], Counter]:
    """The entity type that the model gives to each span of `spans`, and the token usage (with "calls").

    `spans` carry the name of their family as label (a key of KIND_TYPES). `marks` are the spans that the document shows as
    plain marks; a mark at the place of a span to type is left out, so the caller may pass every span of the document. `head`
    gives the language and the kind of the document, as in wide_annotate.annotate. No span makes no call.
    Raise NotPlaced after two answers that fail a check of checked(), with the tokens of both calls.
    """
    from . import wide_annotate  # not at the top of the module: wide_annotate imports this module for its kind step

    if not spans:
        return {}, Counter()
    untyped = sorted({span.label for span in spans} - set(KIND_TYPES))
    if untyped:
        raise ValueError(f"the model types no span of the families {', '.join(untyped)}: code types them (wide_kinds.code_kind)")
    if wide_annotate.OPEN in text or wide_annotate.CLOSE in text:
        raise Rejected("the text holds a mark character")
    ordered = sorted(spans)
    places = {(span.start, span.end) for span in ordered}
    numbered = [Span(span.start, span.end, f"{number}:{span.label}") for number, span in enumerate(ordered, 1)]
    shown = [mark for mark in marks if (mark.start, mark.end) not in places]
    prompt = f"{head}\n\nDOCUMENT\n{wide_annotate.marked(text, [*shown, *numbered])}"
    usage: Counter = Counter()
    problems: list[str] = []
    for _ in range(2):
        retry = f"\n\nAn earlier answer was not usable: {'; '.join(problems)}. Answer again in full." if problems else ""
        answer, used = ask(client, prompt + retry, max_tokens=8000 + 60 * len(ordered))
        usage.update(used, calls=1)
        if answer is None:
            problems = [wide_annotate.CUT_OFF]
            continue
        kinds, problems = checked(answer["kinds"], text, ordered)
        if not problems:
            return kinds, usage
    raise wide_annotate.NotPlaced(f"kinds not placed: {'; '.join(problems)}", dict(usage))


def doc_kinds(client: anthropic.Anthropic, doc: Doc) -> tuple[dict[str, str], dict]:
    """The types that the model gives in one v1 document, by the index of the span in the sorted spans, and the token usage.

    A span of the document without an entity type is a span of the annotator pass; its label is the name of its family. Code
    types it where it can (wide_kinds.code_kind); the model types the rest in one call. Raise Rejected when code gives no
    type to a span of a family that the model does not type (a date, an amount).
    """
    spans = sorted(doc.spans)
    left = [(index, span) for index, (span, kind) in enumerate(zip(spans, doc.meta["span_types"], strict=True))
            if not kind and wide_kinds.code_kind(doc.text, span, doc.meta["layout"]) is None]
    for _, span in left:
        if span.label not in KIND_TYPES:
            raise Rejected(f"code gives no type to the {span.label} span {doc.text[span.start:span.end]!r} and the model types no span of this family")
    head = f"Language: {LANGUAGES[doc.lang]}\nKind of document: {taxonomy.DOCUMENT[doc.meta['document_type']].name}"
    kinds, usage = model_kinds(client, head, doc.text, spans, [span for _, span in left])
    return {str(index): kinds[span] for index, span in left}, dict(usage)


def written_ids(path: Path) -> set[str]:
    """The ids of the documents that have a row in kinds.jsonl. Raise ValueError when a row is of another prompt."""
    if not path.exists():
        return set()
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    other = sorted({row["prompt_sha"] for row in rows} - {PROMPT_SHA})
    if other:
        raise ValueError(f"{path} holds rows of another prompt ({', '.join(sha[:12] for sha in other)}; this prompt is {PROMPT_SHA[:12]}): use a new folder")
    return {row["id"] for row in rows}


def run(client: anthropic.Anthropic, docs_path: Path, out: Path, workers: int) -> dict:
    """Type the documents of a v1 set that have no row in <out>/kinds.jsonl yet. Return the counts of the run.

    Each document gets its row as soon as its call is done, so a run that stops loses only the calls in flight. The failures of
    the run replace <out>/failed.jsonl; a failed document has no row and the next run asks it again. The run writes the system
    prompt to <out>/prompt_<first 12 characters of PROMPT_SHA>.txt, so the text that the hash of the rows stands for is kept.
    """
    from .wide_annotate import NotPlaced  # not at the top of the module: wide_annotate imports this module for its kind step

    docs = list(read_jsonl(docs_path))
    for doc in docs:
        if doc.meta.get("label_space") != V1:
            raise ValueError(f"{doc.id}: the command types {V1} documents, this one has the label space {doc.meta.get('label_space')!r}")
    out.mkdir(parents=True, exist_ok=True)
    done = written_ids(out / "kinds.jsonl")
    (out / f"prompt_{PROMPT_SHA[:12]}.txt").write_text(SYSTEM, encoding="utf-8")
    failed: list[dict] = []
    counts: Counter = Counter()
    tokens: Counter = Counter()
    lock = threading.Lock()
    with (out / "kinds.jsonl").open("a", encoding="utf-8") as rows:
        def job(doc: Doc) -> None:
            types, usage, reason = {}, {}, None
            try:
                types, usage = doc_kinds(client, doc)
            except NotPlaced as problem:
                usage, reason = problem.usage, str(problem)
            except (Rejected, anthropic.APIError) as problem:
                reason = str(problem)
            with lock:
                tokens.update(usage)
                if reason is None:
                    row = {"id": doc.id, "text_sha256": hashlib.sha256(doc.text.encode()).hexdigest(), "prompt_sha": PROMPT_SHA, "types": types, "usage": usage}
                    rows.write(json.dumps(row, ensure_ascii=False) + "\n")
                    rows.flush()
                    counts.update(written=1, typed_by_model=len(types))
                else:
                    failed.append({"id": doc.id, "reason": reason, "usage": usage})

        with ThreadPoolExecutor(workers) as pool:
            list(pool.map(job, [doc for doc in docs if doc.id not in done]))
    (out / "failed.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in failed), encoding="utf-8")
    return {"documents": len(docs), "skipped": sum(doc.id in done for doc in docs), "written": counts["written"], "failed": len(failed),
            "calls": tokens["calls"], "typed_by_model": counts["typed_by_model"], "tokens": {key: tokens[key] for key in USAGE_KEYS}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--docs", type=Path, required=True, help="docs.jsonl of a v1 set of the wide generator")
    parser.add_argument("--out", type=Path, required=True, help="folder for kinds.jsonl and failed.jsonl; a folder with rows is continued")
    parser.add_argument("--workers", type=int, required=True, help="calls at the same time")
    args = parser.parse_args()
    summary = run(anthropic.Anthropic(max_retries=6), args.docs, args.out, args.workers)
    print(json.dumps({"prompt_sha": PROMPT_SHA, **summary}, indent=2))
    if summary["failed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
