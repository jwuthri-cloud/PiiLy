"""Build the value lists of the wide taxonomy that the country pools (pools.py) do not hold.

    PYTHONPATH=src python -m piily.synth.wide_pools --date 2026-11-24
    PYTHONPATH=src python -m piily.synth.wide_pools --date 2026-11-24 --scopes fr FR --types marital_status --rebuild

One list per entity type and scope. A scope is a language (file lang_<code>.json: terms that every country of
the language uses) or a country (file <COUNTRY>.json: names and terms of one country). makers/pooled.py draws
from the two lists of a document: the list of its language and the list of its country. The makers never call
a model; this command calls Claude Haiku 5.5 or Sonnet 5.5 once per stratum and saves what code accepted.

Kinds of list:
- placed: entries of a placed entity type. An entry has the value in its field form, the sex of the person it
  fits (F, M, any) and carrier phrases with the labelled span in square brackets ("wegen [Diebstahls]
  angeklagt"). The span of a carrier may be an inflected form of the value. Code corrects the sex that the
  model gave where the grammar shows it (see agreement()): a carrier whose head word agrees with the person
  ("domicilié au [Guatemala]") gets the sex M, and code adds the same carrier in the feminine form.
- plain: names that are their own text (organisations, districts). A name may hold slots that the maker fills
  ({surname}, {n}, {d}, {h}, {a}).
- code: ICD-10 codes with their term.
The pseudo list "field_labels" of a language file holds the field labels: "labels" for the entries of every placed type and of
the strata with labels of their own (makers/pooled.py reads them), and "type_labels" for every entity type with a sheet or pool
value, by country (makers/common.py reads them: the label that a form, a column header or a key shows for the value). A placed
type has its reviewed labels there. The other types are asked in calls of TYPES_PER_CALL neighbour types, each with its taxonomy
entry. Code keeps a label only if it passes type_label_fault() and if no type of another class owns it in the language: a
second call (the judge) names the one type that a label of two or more classes stands for (see checked_type_labels()). The
answers of both calls are saved with their prompts, so --recheck gives the type labels again from the answers.

Code checks every answer (see clean_*) and counts what it drops. REVIEWED_OUT holds what a reader removed by hand
(with the reason); the builder and --recheck both apply it, so a rebuild cannot bring it back.

Label space v2 (build round 5). The health family has eight classes, and decision D44 gives their borders. The check of a list
(Pool.check) keeps an entry of another class or of another list out: a term of the fixed mental-health list is no diagnosis and no
disability (_not_mental_health), an addiction to a substance, a sleep problem and a mood word are no mental-health condition
(_mental_health), psychotherapy and an addiction service are no care service (_care_service), a sick leave is no employment status
(_at_work), a negation word and a bare yes or no are no value of a use list (_use). A named benefit is INCOME: it is no disability degree
and no administrative health status (_degree, _administrative); an addiction service, a therapy of another kind and a job are no psychiatric
care (_psychiatric_care); the name of a syndrome is no karyotype and a tumour marker no carrier status (_genetic); a kinship without a result
word is no result (_kinship). The lists of 2026-11-24 were split by code along
these borders, without a model call (results/logs/v2_build/pools-health/migrate_pools.py; the fix round of wave 2: fix/migrate_fix.py).
The labelled piece of an annotated list (a value, the span of a carrier) is the term alone: a piece that starts with a verb, an answer word or
the negation word of a denied fact, or that is such a word alone, is dropped (piece_fault; item S11 of batch 5, the lists were corrected by
results/logs/v2_build/batch5/pools/s11_edit.py). An aid, a device, a guide dog and a sign language alone are no impairment: the find prompt
gives an aid in words the class MEDICAL_PROCEDURE, and the list of medical_device_or_implant holds the aids (_impairment; item 7 of the final
step before the run of 30,000 sheets, the lists were corrected by results/logs/v2_build/final_step/pools/item7_edit.py). A record says what it
took from and gave to other lists ("moved_in", "moved_out"), and the record of a prompt says when its stratum came from another list or was
filled by code and never asked ("moved"). The file of a scope is written in one step (write_scope).

The border between REGION_OR_COUNTRY and LOCATION (decision S05, wave 3). The list of region_or_state of a country holds only what the gazetteer
(gazetteer.region_of) knows as a first-level region of its state or as a larger area of it (_first_level). A unit below the first level (a
département, a county, a province of Spain or of Belgium, a region of Québec) is an entry of the list of district_or_county, stratum
"region_level": it keeps the carriers that it had as a region. The letter codes of the regions and the ISO codes of the countries are the list
of region_or_country_code_in_address_field: a code stands only under a field label. The areas larger than a country are the closed list of
supranational_area (the names of the gazetteer). The lists of 2026-11-24 were split by code (results/logs/v2_build/pools-places/migrate_places.py).

The pseudo list "place_links" of a country file says where each place of the place pool (pools.py) lies: the name of its region as the list of
region_or_state writes it, its county and up to four of its quarters; and for the region list which name a code stands for and which names lie
around a name (see checked_links()). makers/common.py reads it: every place value of a person is a part of one home. One call asks the regions,
then calls of PLACES_PER_CALL places ask the places; the answers are saved with their prompts, so --recheck gives the links again.

The pseudo list "address_parts" of six country files holds the names in the special forms of a home (PART_STRATA: house names, lieux-dits,
landmark roads and landmarks, the numbers of the Brazilian federal highways), MIN_PART_NAMES or more per stratum. makers/common.py reads them. Each list records its model, the date given
by --date, the prompts and the counts. A rerun asks only what is missing: a new list, a new stratum of a list
(its entries are added to the list), a new label id, or the entity types with fewer than MIN_TYPE_LABELS field labels or with a kind of number
that no written label names (unnamed_kinds). --rebuild builds the
chosen lists again from nothing (for "field_labels": also the reviewed labels of the placed types). --recheck calls no model:
it applies the checks of today to the saved lists.
"""

from __future__ import annotations

import argparse
import difflib
import functools
import json
import math
import os
import re
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass

import anthropic

from . import gazetteer, taxonomy, wide_kind_model, wide_kinds
from .makers import KEY_LABEL, government
from .makers.common import ADDRESS_PARTS, PLACE_LINKS, TRADE_FIRMS, TRADES, TYPE_LABELS, names_its_owner, pool_names
from .makers.pooled import (
    EXPORT_KEY,
    FIELD_LABELS,
    FOREIGN_SPELLING,
    NO_ESZETT,
    OUTSIDE_FIRST_WORDS,
    DISTRICT_LABELS,
    POSTCODE_SHAPE,
    REGION_LABELS,
    REGION_LEVEL,
    SLOT,
    WIDE_POOLS,
    outside_word,
    scope_file,
)
from .pools import ALLOWED_MODELS, COUNTRIES
from .pools import POOLS as COUNTRY_POOLS

HAIKU, SONNET = "claude-haiku-5-5", "claude-sonnet-5-5"
LANGUAGE_NAMES = {"en": "English", "fr": "French", "es": "Spanish", "de": "German", "it": "Italian", "pt": "Portuguese"}
LANGUAGE_OF = {country: language for language, countries in taxonomy.LANGUAGE_COUNTRIES.items() for country in countries}
SEXES = ("F", "M", "any")
MAX_TOKENS = 16000
ATTEMPTS = 3  # per call, when the answer is cut at MAX_TOKENS
MAX_VALUE_LENGTH, MAX_CARRIER_LENGTH, MAX_LABEL_LENGTH = 90, 140, 45
MIN_SPAN_SIMILARITY = 0.6  # between the span of a carrier and the value of its entry
# A value or span that starts with one of these words in lower case holds an article or an elided preposition: a boundary error.
ARTICLES = {
    "en": {"the", "a", "an"},
    "fr": {"le", "la", "les", "l'", "un", "une", "des", "du", "d'"},
    "es": {"el", "la", "los", "las", "un", "una", "unos", "unas"},
    "de": {"der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "einem", "einer", "eines"},
    "it": {"il", "lo", "la", "i", "gli", "le", "l'", "un", "uno", "una", "un'", "d'"},
    "pt": {"o", "a", "os", "as", "um", "uma"},
}
FIRST_WORD = re.compile(r"[^\W\d_]+'?")
WORD = re.compile(r"[^\W\d_][\w'’-]*")
ICD10 = re.compile(r"[A-TV-Z]\d{2}(\.[0-9A-Z]{1,4})?")
# Brands of real banks, insurers and health funds of the project countries: a name that holds one is not invented. Not complete.
REAL_FINANCE_BRANDS = re.compile(
    r"\b("
    "Crédit Agricole|Crédit Mutuel|Caisse d'[ÉE]pargne|Banque Populaire|BNP|Société Générale|LCL|Banque Postale|CIC|AXA|MAIF|MACIF|MAAF|Groupama|MGEN|"
    "Harmonie Mutuelle|Allianz|Generali|Matmut|GMF|Malakoff|Chase|Wells Fargo|Bank of America|Citibank|State Farm|Geico|Allstate|Aetna|Cigna|Blue Cross|"
    "Kaiser|Humana|Prudential|MetLife|Capital One|Liberty Mutual|Anthem|UnitedHealth|Barclays|Lloyds|HSBC|NatWest|Santander|Nationwide|Aviva|Bupa|"
    "Legal & General|Halifax|Royal Bank|AIB|Bank of Ireland|Permanent TSB|VHI|Laya|Irish Life|Ulster Bank|Commonwealth Bank|Westpac|ANZ|Medibank|Suncorp|"
    "NRMA|RBC|Scotiabank|BMO|CIBC|Desjardins|Manulife|Manuvie|Sun Life|Banque Nationale|Banque Laurentienne|KBC|Belfius|Fortis|Argenta|Ethias|Solidaris|"
    "Partenamut|UBS|Credit Suisse|PostFinance|Swiss Life|Helsana|Swica|Banque Cantonale|Kantonalbank|BBVA|CaixaBank|Sabadell|Bankinter|Mapfre|"
    "Mutua Madrileña|Sanitas|Adeslas|Unicaja|Ibercaja|Abanca|Banamex|Banorte|Banco Azteca|Inbursa|Banco de la Nación|Banco Galicia|Banco Macro|OSDE|"
    "Swiss Medical|Bancolombia|Davivienda|Sura|Suramericana|Colpatria|Compensar|Colpensiones|Seguros Bolívar|Deutsche Bank|Commerzbank|AOK|Barmer|"
    "Techniker|DAK|HUK|Ergo|Debeka|Postbank|Signal Iduna|Erste Bank|BAWAG|Uniqa|Wiener Städtische|Intesa|UniCredit|BPER|Banco BPM|Monte dei Paschi|"
    "Unipol|UnipolSai|Mediolanum|Caixa Geral|Millennium|BPI|Novo Banco|Fidelidade|Montepio|Itaú|Bradesco|Banco do Brasil|Nubank|Unimed|Amil|SulAmérica|"
    "Porto Seguro|Sicredi|Sicoob|Banrisul|ING|TD Bank"
    r")\b"
)


def _feminine_a(words: str) -> dict[str, str]:
    """Spanish, Portuguese and Italian words whose feminine form ends in -a."""
    return {word: word[:-1] + "a" for word in words.split()}


# A word at the head of a carrier that agrees with the sex of the person: masculine -> feminine ("domicilié au [Guatemala]", "tratado por
# [asma]"). The models gave many such carriers the sex "any". Not complete: the words that the lists of 2026-11-24 hold.
AGREEING = {
    "fr": {
        "suivi": "suivie", "surnommé": "surnommée", "scolarisé": "scolarisée", "traité": "traitée", "installé": "installée", "connu": "connue",
        "domicilié": "domiciliée", "adhérent": "adhérente", "appelé": "appelée", "inscrit": "inscrite", "équipé": "équipée", "pratiquant": "pratiquante",
        "patient": "patiente", "classé": "classée", "mis": "mise", "muni": "munie", "placé": "placée", "reconnu": "reconnue", "considéré": "considérée",
        "venu": "venue", "sympathisant": "sympathisante", "touché": "touchée", "engagé": "engagée", "soigné": "soignée", "puni": "punie",
        "accompagné": "accompagnée", "appareillé": "appareillée", "surveillé": "surveillée", "nommé": "nommée", "détenteur": "détentrice",
        "indemnisé": "indemnisée", "couvert": "couverte", "signalé": "signalée", "déclaré": "déclarée", "issu": "issue", "sorti": "sortie",
        "prévenu": "prévenue", "accusé": "accusée", "visé": "visée", "orienté": "orientée", "entré": "entrée", "utilisateur": "utilisatrice",
        "programmé": "programmée", "arrivé": "arrivée", "né": "née", "dit": "dite", "atteint": "atteinte", "porteur": "porteuse", "opéré": "opérée",
        "hospitalisé": "hospitalisée", "vacciné": "vaccinée", "condamné": "condamnée", "admis": "admise", "diagnostiqué": "diagnostiquée",
        "poursuivi": "poursuivie", "incarcéré": "incarcérée", "détenu": "détenue", "employé": "employée", "salarié": "salariée", "diplômé": "diplômée",
        "affilié": "affiliée", "syndiqué": "syndiquée", "encarté": "encartée", "élu": "élue", "converti": "convertie", "baptisé": "baptisée",
        "croyant": "croyante", "licencié": "licenciée", "réformé": "réformée", "exempté": "exemptée", "naturalisé": "naturalisée",
        "régularisé": "régularisée", "adressé": "adressée", "reçu": "reçue", "élevé": "élevée", "retraité": "retraitée", "électeur": "électrice",
        "militant": "militante", "candidat": "candidate", "parti": "partie", "passé": "passée", "revenu": "revenue", "resté": "restée",
        "devenu": "devenue", "retourné": "retournée", "tombé": "tombée", "mort": "morte", "décédé": "décédée", "fiché": "fichée", "interdit": "interdite",
        "surendetté": "surendettée", "endetté": "endettée", "expulsé": "expulsée", "débouté": "déboutée", "protégé": "protégée", "habilité": "habilitée",
        "mobilisé": "mobilisée",
    },
    "es": _feminine_a(
        "domiciliado apodado titulado matriculado originario promovido tratado medicado anticoagulado antiagregado procesado derivado valorado conectado "
        "programado acreditado habilitado agremiado acusado imputado vinculado sindicalizado registrado inscripto inscrito incluido reportado adulto "
        "presunto afiliado diagnosticado operado ingresado vacunado condenado detenido empleado jubilado graduado licenciado egresado casado alérgico "
        "empadronado radicado censado internado hospitalizado intervenido sometido atendido remitido contratado despedido desempleado naturalizado "
        "nacionalizado conocido llamado considerado declarado reconocido clasificado investigado sancionado multado embargado bautizado convertido "
        "criado educado"
    ) | {"trabajador": "trabajadora", "portador": "portadora"},
    "pt": _feminine_a(
        "chamado conhecido tratado oriundo internado vacinado acamado monitorizado ligado sujeito apontado registrado registado devoto acusado inscrito "
        "integrado habilitado diplomado nascido originário indiciado classificado pronunciado aluno vindo filiado diagnosticado operado medicado "
        "condenado detido empregado aposentado reformado formado licenciado casado alérgico submetido atendido encaminhado contratado despedido "
        "demitido desempregado naturalizado considerado declarado reconhecido investigado batizado convertido criado educado apelidado matriculado "
        "domiciliado radicado associado sindicalizado negativado cadastrado seguido acompanhado"
    ) | {"cidadão": "cidadã", "eleitor": "eleitora", "portador": "portadora", "trabalhador": "trabalhadora"},
    "it": _feminine_a(
        "detto chiamato soprannominato cittadino iscritto alunno registrato dotato collegato candidato passeggero alimentato colpito qualificato ammesso "
        "bambino ricoverato operato sottoposto affetto seguito nato domiciliato trattato curato vaccinato condannato detenuto impiegato assunto "
        "licenziato disoccupato laureato diplomato sposato allergico arrestato indagato imputato accusato denunciato segnalato battezzato convertito "
        "cresciuto educato conosciuto considerato dichiarato riconosciuto classificato tesserato occupato ricercato ospitato interessato assistito"
    ) | {"portatore": "portatrice", "studente": "studentessa", "lavoratore": "lavoratrice"},
    "de": {"Träger": "Trägerin"},
}
# What may stand before the agreeing word: a verb of being, then an adverb.
BEFORE_AGREEING = {
    "fr": r"(?:(?:est|était|reste|sera|a été|avait été|se dit|se déclare|se sait|n'est pas|n'est plus)\s+)?(?:(?:actuellement|déjà|toujours|récemment|désormais|encore|aussi|bien|longtemps|régulièrement|également)\s+)?",
    "es": r"(?:(?:es|está|fue|ha sido|estuvo|quedó|se encuentra|sigue|figura|consta)\s+)?(?:(?:actualmente|ya|también)\s+)?",
    "pt": r"(?:(?:é|está|foi|tem sido|esteve|ficou|encontra-se|continua|consta)\s+)?(?:(?:atualmente|já|também)\s+)?",
    "it": r"(?:(?:è|era|risulta|viene|resta|rimane|è stato|era stato)\s+)?(?:(?:attualmente|già|anche|regolarmente)\s+)?",
    "de": r"(?:(?:ist|war|als|bleibt)\s+)?",
}
AUXILIARY_FEMININE = {"it": ("stato ", "stata ")}  # "è stato ricoverato" -> "è stata ricoverata"
# An agreeing word that is also a noun, or that may agree with the value, counts only before these words ("suivi pour", not "suivi de grossesse").
AFTER_AGREEING = {
    "fr": {
        "suivi": r"\s+(?:pour|en|par|à|au|aux|chez|depuis|dans|sous|régulièrement)\b", "reçu": r"\s+(?:en|à|au|par)\b", "parti": r"\s+(?:vivre|en|à|au|pour|s')",
        "passé": r"\s+(?:par|en|à|au)\b", "dit": r"\s+\[", "employé": r"\s+(?:comme|en|à|au|chez|par)\b", "salarié": r"\s+(?:\[|en|à|au|chez|de)",
        "élevé": r"\s+(?:dans|par|en|à)\b", "interdit": r"\s+(?:\[|de)", "mort": r"\s+(?:d'|des|à|en|par)", "pratiquant": r"\s+(?:\[|comme|depuis)",
        "déclaré": r"\s+(?:\[|en|comme|à)", "considéré": r"\s+comme\b",
    },
    "es": {"llamado": r"\s+(?:\[|por)", "tratado": r"\s+(?:por|con|de|en)\b", "derivado": r"\s+(?:a|al|por|desde)\b", "conocido": r"\s+(?:como|por|en)\b",
           "registrado": r"\s+(?:como|en)\b", "declarado": r"\s+(?:\[|como|en)", "reconocido": r"\s+como\b", "clasificado": r"\s+(?:como|en)\b"},
    "pt": {"sujeito": r"\s+(?:a|à|ao)\b", "chamado": r"\s+(?:de|no|nas|na|pelos|pela|\[)", "ligado": r"\s+(?:a|à|ao)\b", "seguido": r"\s+(?:em|na|no|por|pela|pelo)\b",
           "formado": r"\s+(?:em|pela|pelo|na|no)\b", "registado": r"\s+(?:como|em|no|na)\b", "registrado": r"\s+(?:como|em|no|na)\b",
           "declarado": r"\s+(?:\[|como)", "reconhecido": r"\s+como\b", "classificado": r"\s+(?:como|em)\b"},
    "it": {"seguito": r"\s+(?:da|dal|dalla|dai|presso|in|per)\b", "detto": r"\s+\[", "nato": r"\s+(?:a|in|con|da)\b", "interessato": r"\s+(?:da|dal|dalla)\b",
           "occupato": r"\s+(?:come|presso|in)\b", "segnalato": r"\s+(?:in|alla|al|per|come|ai)\b", "registrato": r"\s+(?:come|in|presso|al|alla)\b",
           "dichiarato": r"\s+(?:\[|come)", "riconosciuto": r"\s+come\b", "classificato": r"\s+come\b"},
    "de": {},
}
ENGLISH_PRONOUNS = {"M": re.compile(r"\b(?:he|him|his|himself)\b", re.IGNORECASE), "F": re.compile(r"\b(?:she|her|hers|herself)\b", re.IGNORECASE)}

# Removed by hand after reading the lists (review of 2026-11-24); the builder and --recheck apply it. (scope, list id) -> values.
REVIEWED_OUT = {
    # A court of a kind, or a body whose name needs its country: general words only have no ORGANIZATION label (review of 2026-11-25). The files
    # hold the named forms in their place ("Dublin Circuit Court", "High Court of Ireland", "Ontario Superior Court of Justice").
    ("IE", "public_body_name"): {"Supreme Court", "Court of Appeal", "High Court", "Circuit Court", "District Court", "Coroner's Court", "Court of Criminal Appeal",
                                 "Courts Service"},
    ("CA", "public_body_name"): {"Superior Court of Justice"},
    ("MX", "public_body_name"): {"Tribunal Agrario"},
    ("fr", "security_question_answer"): {"été"},  # PASSWORD is a closed class and "été" stands in nearly every French text: the document is rejected
    ("es", "security_question_answer"): {"Mora", "Cuervo"},  # surnames of the name pool
    ("fr", "marital_status"): {"M."},  # reads as the title Monsieur ("état civil : M.")
    ("AR", "region_or_country_code_in_address_field"): set("ABCDEFGHJKLMNPQRSTUVWXYZ"),  # the ISO 3166-2 letters of the provinces: forms do not write them
    ("AU", "region_or_state"): {"Coral Sea Islands", "Heard Island and McDonald Islands", "Ashmore and Cartier Islands"},  # nobody lives there
    ("de", "person_alias_nickname"): {"Smithy", "Tommo"},  # English examples of the prompt
    ("fr", "postal_address_other_country"): {"Sandyford Road {n}, Dublin 16", "Pearse Street {n}, Dublin 2"},  # Ireland is a country of the project
    ("de", "postal_address_other_country"): {"O'Connell Street {n}, Dublin 1"},
    ("it", "person_alias_nickname"): {"Conchi"},  # a Spanish example of the prompt
    # An empty answer is no fact of a person and has no label (hand check of pilot 4: "Confession : non déclarée" was a RELIGION span).
    ("fr", "religion_or_belief"): {"non déclarée", "aucune"},
    ("it", "religion_or_belief"): {"non dichiarata", "nessuna"},
    ("en", "vaccination_status"): {"vaccination status unknown"},
    # The lists of label space v2, read by hand on 2026-11-26 (substance use, self-harm, sick leave; six languages). Reasons: a word with
    # another first meaning (dip, pipa, colle, Pilze: a span on it is wrong in most texts); a word that names no use, no leave or no
    # treatment of a substance problem (a household, a history form, a scene, a medical board, a general rehabilitation centre); a court
    # order (CRIMINAL_RECORD); a legal status (incapacitado); a medicine by name (Fentanyl); a role of another person (psicólogo).
    ("en", "sti_or_hiv_status"): {"HIV status unknown"},  # an empty answer
    ("en", "tobacco_use"): {"dip"},
    ("en", "sick_leave_or_work_incapacity"): {"off work", "signed off"},
    ("en", "substance_use_treatment"): {"rehabilitation centre", "intensive outpatient programme", "drug court programme", "drug rehabilitation requirement",
                                        "alcohol treatment requirement"},
    ("fr", "tobacco_use"): {"sevrage tabagique", "fumeur de joints de tabac"},
    ("fr", "drug_use"): {"colle"},
    ("fr", "self_harm_or_suicidality"): {"lettre d'adieu"},
    ("fr", "sick_leave_or_work_incapacity"): {"accident de travail", "malade", "mi-temps thérapeutique", "billet du médecin"},  # the last two: of one country
    ("es", "tobacco_use"): {"pipa"},
    ("es", "sick_leave_or_work_incapacity"): {"incapacitada", "incapacitado", "enferma", "enfermo"},  # a bare word for "sick" names no leave
    ("es", "substance_use_treatment"): {"centro de rehabilitación", "clínica de rehabilitación", "psicólogo de adicciones", "psicóloga de adicciones"},
    ("de", "tobacco_use"): {"Raucherhusten", "Nichtraucherhaushalt", "Raucherstatus", "Raucheranamnese"},
    ("de", "drug_use"): {"Beschaffungskriminalität", "Drogenszene", "Drogenszene-Kontakte", "Konsumentin", "Konsument", "Pilze", "Drogenkonsumenten", "Fentanyl",
                         "Drogenanamnese"},
    ("de", "sick_leave_or_work_incapacity"): {"ausgefallen", "Beschäftigungsverbot", "krank", "Krankenstand", "im Krankenstand"},  # Krankenstand: Austria
    ("de", "substance_use_treatment"): {"Langzeittherapie"},
    ("it", "tobacco_use"): {"pipa"},
    ("it", "alcohol_use"): {"bevute", "drinking pattern a rischio"},
    ("it", "sick_leave_or_work_incapacity"): {"certificato medico", "prognosi riservata", "in malattia da", "in astensione dal lavoro"},
    ("it", "substance_use_treatment"): {"programma residenziale", "programma semiresidenziale", "programma di riabilitazione", "programma di recupero",
                                        "percorso in comunità", "unità di strada", "servizio di tossicologia", "terapia sostitutiva"},
    ("pt", "alcohol_use"): {"só ao fim de semana"},
    ("pt", "sick_leave_or_work_incapacity"): {"junta médica", "doença", "doente"},
    ("pt", "substance_use_treatment"): {"clínica de reabilitação", "centro de reabilitação", "programa de reabilitação", "clínica de recuperação",
                                        "centro de recuperação", "internamento compulsivo"},
    # Country lists. A self-help group: only the fellowships for a substance problem that the reader knows as real in the country; a group
    # for another problem (neurosis, overeating, technology), a group for relatives, a treatment institution, a federation of professionals,
    # an insurer (Croix Bleue in Quebec), a generic name and a name that the reader could not place are out. No source was read.
    **{(country, "self_help_group_membership"): names for country, names in {
        "US": {"Celebrate Recovery"}, "GB": {"In The Rooms", "Double Trouble in Recovery", "Self-Management and Recovery Training"},
        "IE": {"Rational Recovery", "Self Management and Recovery Training", "Pills Anonymous"},
        "AU": {"Hello Sunday Morning", "Celebrate Recovery", "Self-Management and Recovery Training", "Smart Recovery Australia"},
        "CA": {"Alcooliques Anonymes", "Narcotiques Anonymes", "Celebrate Recovery"},
        "FR": {"Fédération Addiction", "Santé Alcool Respect", "SMART Recovery France", "Fumeurs Anonymes", "Nicotine Anonymous", "Joie et Santé"},
        "BE": {"Les Alcooliques Anonymes", "Les Narcotiques Anonymes", "Cocaïne Anonymes", "Marijuana Anonymes", "Santé Mentale et Dépendance", "Croix Bleue de Belgique",
               "Fumeurs Anonymes", "Nicotine Anonymous", "Mouvement Vie Libre"},
        "CH_FR": {"Les Amis de la Croix-Bleue", "Croix-d'Or", "Marijuana Anonyme", "Fumeurs Anonymes", "Vie Libre"},
        "QC": {"Croix Bleue", "Mouvement Aide et Support aux Dépendants", "Toxicomanes Anonymes", "Marijuana Anonymes", "Fumeurs Anonymes"},
        "ES": {"Hermanos de la Cruz Blanca", "Cruz Azul", "Cocaína Anónimos", "Fumadores Anónimos", "Drogadictos Anónimos", "Asociación Española de Alcohólicos Rehabilitados"},
        "MX": {"Neuróticos Anónimos", "Comedores Compulsivos Anónimos", "Centros de Integración Juvenil", "Jóvenes Alcohólicos Anónimos", "Cocaína Anónimos",
               "Fumadores Anónimos"},
        "AR": {"Neuróticos Anónimos", "Adictos Anónimos", "Heroína Anónimos", "Drogadictos Anónimos", "Cocaína Anónimos", "Fumadores Anónimos"},
        "CO": {"Neuróticos Anónimos", "Comunidad Terapéutica", "Amor Exigente", "Recuperación SMART", "Marihuanos Anónimos", "Nicotina Anónimos",
               "Alcohólicos Anónimos de Colombia", "Grupo Alcohólicos Anónimos", "Grupo de Narcóticos Anónimos", "Drogadictos Anónimos", "Cocaína Anónimos",
               "Fumadores Anónimos"},
        "DE": {"Selbsthilfegruppe Crystal Meth", "Marihuana Anonymous", "Anonyme Nikotinabhängige", "Narcotics Anonymous Deutschland", "Blaues Kreuz in Deutschland",
               "Guttempler-Orden"},
        "AT": {"Rauchfrei Selbsthilfegruppe", "Selbsthilfegruppe Alkohol", "Anonyme Drogenabhängige", "Nikotin Anonym", "Cannabis Anonym", "Kreuzbund"},
        "CH_DE": {"Croix-Bleue", "Rauchfrei-Selbsthilfegruppe", "Kreuzbund", "Guttempler"},
        "IT": {"Alcoholics Anonymous", "Narcotics Anonymous", "Nicotine Anonymous", "Droghe Anonime", "Marijuana Anonimi", "Fumatori Anonimi", "Crystal Meth Anonymous",
               "Associazione Club Alcologici Territoriali"},
        "PT": {"Comedores Compulsivos Anónimos", "Cruz Azul", "Grupo de Auto-Ajuda Amor Exigente", "Cristal Meth Anónimos", "Fumadores Anónimos", "Nicotina Anónimos"},
        "BR": {"Maconheiros Anônimos", "Tabagistas Anônimos", "Amor-Exigente", "Neuróticos Anônimos", "Dependentes de Tecnologia Anônimos"},
    }.items()},
    # An official service of a substance problem is a kind of service: the name of one organisation or of a public office is an ORGANIZATION
    # span, a court order is CRIMINAL_RECORD, a role is another person, a general unit is no service for a substance problem, a phone line
    # is no treatment.
    **{(country, "substance_use_treatment"): names for country, names in {
        "US": {"drug court", "DUI school", "partial hospitalization program", "intensive outpatient program", "quitline"},
        "GB": {"Change Grow Live", "Turning Point", "Addaction", "alcohol liaison nurse"}, "IE": {"addiction counsellor"},
        "AU": {"Direct Line", "drug court program", "Drug Court", "Quitline", "Alcohol and Drug Information Service", "ADIS"},
        "CA": {"mental health and addictions", "residential treatment"},
        "FR": {"ANPAA"}, "BE": {"centre de télé-accueil", "CSAPA", "Infor-Drogues", "Alcooliques Anonymes", "CAT"}, "CH_FR": {"Fondation Phénix"},
        "QC": {"Centre Dollard-Cormier", "Maison Jean Lapointe", "Drogue : aide et référence", "Alcool Info-Service", "J'arrête, j'y gagne", "Parcours en dépendance",
               "Ligne j'arrête"},
        "MX": {"CONADIC", "CAAF", "CIJ", "Centros de Integración Juvenil", "Centro Nueva Vida", "Línea de la Vida"},
        "AR": {"SEDRONAR", "Hospital Nacional en Red", "Programa Nacional de Control del Tabaco"},
        "DE": {"Psychosoziale Betreuung"}, "AT": {"Rauchfrei-Telefon"}, "IT": {"Unità di Strada"}, "BR": {"Consultório na Rua", "UA", "UAI", "Redução de Danos"},
    }.items()},
    # A leave of the person for the health of the person: no slang for a false sick day, no leave for a relative, no end of a leave, no accident
    # or occupational disease without the leave word, no certificate of any kind.
    **{(country, "sick_leave_or_work_incapacity"): names for country, names in {
        "US": {"off work"}, "GB": {"SSP"}, "AU": {"sickie", "personal leave", "carer's leave"}, "FR": {"accident du travail", "maladie professionnelle"},
        "BE": {"maladie", "certificat médical"}, "AR": {"alta médica", "certificado médico", "enfermedad profesional"},
        "IT": {"certificato medico", "infortunio sul lavoro", "malattia professionale", "comporto"}, "PT": {"junta médica"},
    }.items()},
    # ---- the review of the reviewers of wave 2 (2026-11-26, results/logs/v2_build/review2-health), by list ----
    # A bare "none" is an empty answer, like "not stated" (the terms "no religion", "sans religion", "konfessionslos" stay; French and Italian: above).
    ("en", "religion_or_belief"): {"None"}, ("es", "religion_or_belief"): {"ninguna"}, ("de", "religion_or_belief"): {"keine"},
    # A term of one country in the list of a language goes to persons of the other countries (a French school plan for a pupil of Quebec):
    # the list of that country holds it. A benefit is INCOME. A word that names no topic ("sick") is no leave.
    ("en", "special_needs_plan_or_accommodation"): {"EHCP", "504 plan", "Disabled Students' Allowance"},
    ("fr", "special_needs_plan_or_accommodation"): {"PAP", "PAI", "PPS", "PPRE", "AESH", "AVS", "RASED", "classe ULIS", "CNED", "projet d'accueil individualisé"},
    ("pt", "special_needs_plan_or_accommodation"): {"intérprete de Libras", "atendimento educacional especializado", "relatório técnico-pedagógico", "sala de recursos"},
    ("GB", "special_needs_plan_or_accommodation"): {"Disabled Students' Allowance", "SENCo"}, ("US", "special_needs_plan_or_accommodation"): {"gifted and talented"},
    # A verb form is not the shortest term; a word for stuttering or for muteness is a speech impairment (the list of disabilities holds it).
    ("pt", "self_harm_or_suicidality"): {"suicidou-se", "tentou suicidar-se"},
    ("fr", "mental_health_condition"): {"mutisme"}, ("it", "mental_health_condition"): {"balbuzie"},
    # A chromosome finding is GENETIC_DATA (class text: trisomy 21): the list of karyotypes holds it.
    ("fr", "disability_or_impairment"): {"trisomie 21"}, ("de", "disability_or_impairment"): {"Trisomie 21"},
    # A brand name of a drug is MEDICATION; a negated value; an act that shows no abortion and no purpose of its own.
    ("pt", "contraception_or_fertility_treatment"): {"Mirena"}, ("en", "contraception_or_fertility_treatment"): {"Depo-Provera injection"},
    ("es", "contraception_or_fertility_treatment"): {"sin método anticonceptivo"}, ("es", "abortion_or_miscarriage"): {"legrado"},
    ("pt", "abortion_or_miscarriage"): {"abortou"},  # a verb form
    ("it", "gender_affirming_care"): {"orchiectomia"},
    # No directive and no donor status: a person of trust and a mandate for incapacity (legal capacity), a bare word (donor, resuscitation),
    # a request for assisted dying, a register and an organisation.
    ("fr", "care_directive_or_donor_status"): {"personne de confiance", "mandat de protection future", "mandat d'inaptitude"},
    ("de", "care_directive_or_donor_status"): {"Reanimation"}, ("es", "care_directive_or_donor_status"): {"donante"},
    **{(country, "care_directive_or_donor_status"): names for country, names in {
        "FR": {"personne de confiance"}, "QC": {"aide médicale à mourir", "demande anticipée d'aide médicale à mourir", "RCR", "mandat de protection"},
        "CO": {"donante"}, "PT": {"RENTEV"}, "CH_FR": {"Swisstransplant", "mandat pour cause d'inaptitude"},
    }.items()},
    # Official psychiatric care: no named institution (ORGANIZATION), no service for a substance problem (SUBSTANCE_USE), no service that is
    # not psychiatric, no law and no tribunal, no bare number of a form or a section ("Section 2" stands in every contract), no term of
    # another country (CAMHS in the United States and in Canada), no legal guardianship.
    **{(country, "psychotherapy_or_psychiatric_care"): names for country, names in {
        "US": {"CAMHS", "Baker Act"}, "CA": {"CAMHS", "Form 1", "Form 3", "Mental Health Act"}, "GB": {"Section 2", "Section 3", "Section 136", "Mental Health Act"},
        "IE": {"Mental Health Act", "Mental Health Tribunal"}, "AU": {"Mental Health Act", "Mental Health Tribunal", "Headspace"},
        "BE": {"loi relative à la protection de la personne des malades mentaux"},
        "QC": {"CLSC", "Programme d'aide aux employés", "Centre de prévention du suicide", "loi P-38"},
        "MX": {"Instituto Nacional de Psiquiatría", "Hospital Psiquiátrico Fray Bernardino Álvarez", "Hospital Psiquiátrico Juan N. Navarro",
               "Hospital Psiquiátrico Infantil Juan N. Navarro", "Centros de Integración Juvenil", "Línea de la Vida"},
        "AR": {"CPA"}, "DE": {"PsychKG", "Betreuung nach BGB"}, "AT": {"UbG"}, "CH_DE": {"Psychiatrische Universitätsklinik Zürich"},
        "IT": {"SERD", "consultorio familiare"}, "BR": {"CAPS AD", "Unidade de Acolhimento"},
    }.items()},
    # A status, not the name of a benefit ("incapacidad temporal" is the leave; the benefit is the "prestación por incapacidad temporal").
    ("ES", "benefit_received"): {"incapacidad permanente absoluta", "gran invalidez", "incapacidad temporal", "baja por enfermedad", "baja por maternidad"},
    ("CO", "benefit_received"): {"incapacidad"},
    # An official disability status, degree or care level: no benefit by an abbreviation that the benefit check does not see, no scheme and no
    # service without a level, no plan of a school (its own list), no fitness verdict (its own list), no code of a diagnosis, no impairment in
    # words without a degree (the list of disabilities of the language holds it: wheelchair user, sordo, cego, cadeirante).
    **{(country, "disability_degree_or_care_level"): names for country, names in {
        "US": {"IEP", "504 plan", "wheelchair user", "legally blind", "deaf", "ADL assistance", "hospice care", "Medicaid waiver participant",
               "disabled veteran"},  # the last: the list of military statuses holds it (OCCUPATION)
        "GB": {"PIP", "higher rate mobility component", "enhanced rate daily living component", "support group", "EHCP", "Education, Health and Care Plan",
               "SEN support", "Motability", "Universal Credit LCWRA", "wheelchair user", "Access to Work", "Continuing Healthcare funding",
               # of the second answer (ask_again.py): an impairment in words, a scheme of employers, a term of no British scale
               "partially sighted", "Disability Confident", "enhanced rate mobility component", "severely disabled", "Level 1 care", "NHS Continuing Healthcare",
               "Deafblind"},
        "IE": {"Disabled Drivers and Disabled Passengers Scheme", "Medical Card", "Long-Term Illness Scheme", "Home Support Package", "Fair Deal", "wheelchair user",
               "Personal Assistant hours", "Special Needs Assistant", "Blue Badge holder", "severely visually impaired",
               "Disabled Drivers and Passengers Tax Relief holder", "medical card holder due to disability", "Fair Deal approved"},
        "AU": {"Support at Home", "Blue Badge holder", "Extreme Disablement Adjustment rate", "Specific Disability Adjustment", "Level 3 NDIS funding"},
        "CA": {"Disability Tax Credit", "legally blind", "Assured Income for the Severely Handicapped"},
        "FR": {"AAH", "PCH", "inapte au travail"}, "BE": {"échelle de Katz"},
        "CH_FR": {"supplément pour soins intenses", "contribution d'assistance", "prestations complémentaires AI", "mesures de réadaptation AI", "mesures médicales AI",
                  "APA"},
        "QC": {"déficience physique", "RQTH"},  # RQTH: of France
        "ES": {"movilidad reducida", "usuario de silla de ruedas", "usuaria de silla de ruedas", "ciego total", "ciega total", "sordo profundo", "sorda profunda"},
        "MX": {"discapacidad motriz", "discapacidad visual", "discapacidad auditiva", "discapacidad múltiple", "usuario de silla de ruedas", "usuaria de silla de ruedas"},
        "AR": {"discapacidad motora", "discapacidad visual", "discapacidad auditiva", "discapacidad visceral", "usuario de silla de ruedas", "usuaria de silla de ruedas",
               "dependencia", "Símbolo Internacional de Accesibilidad", "Programa Incluir Salud", "prestaciones básicas para personas con discapacidad",
               "Prestación Básica de Discapacidad"},
        "CO": {"discapacidad física", "discapacidad visual", "discapacidad auditiva", "discapacidad múltiple", "sordoceguera", "usuario de silla de ruedas",
               "usuaria de silla de ruedas"},
        "DE": {"Rollstuhlfahrer", "Rollstuhlfahrerin"}, "CH_DE": {"IV-Rentner", "IV-Rentnerin", "Assistenzbeitrag", "Schwerbehinderung"},
        "IT": {"cieco assoluto", "cieca assoluta", "sordo", "sorda", "ipovedente"},
        "PT": {"cego", "cega", "surdo", "surda", "utilizador de cadeira de rodas", "utilizadora de cadeira de rodas", "acamado", "acamada"},
        "BR": {"deficiência física", "deficiência visual", "deficiência auditiva", "deficiência múltipla", "cego", "cega", "surdo", "surda", "cadeirante",
               "isenção de IR por moléstia grave", "necessita de cuidador", "CID-10 F84"},
    }.items()},
    # An administrative status that shows a health condition without its name: no cover, card or scheme that every insured person or every
    # person of low income can have (it shows no health fact), no care service, no pregnancy, no term of another country (ALD in Quebec).
    **{(country, "administrative_health_status"): names for country, names in {
        "US": {"hospice care", "FMLA leave"}, "GB": {"MatEx"}, "IE": {"Drugs Payment Scheme", "Medical Card", "GP Visit Card"},
        "AU": {"Pharmaceutical Benefits Scheme Safety Net card", "Health Care Card", "Companion Card", "Gold Card", "Medical Certificate for Special Consideration"},
        "CA": {"Special Authorization", "Exceptional Access Program", "Trillium Drug Program", "Fair PharmaCare", "Plan G", "Palliative Care Drug Plan"},
        "FR": {"CMU-C"}, "BE": {"intervention majeure", "maximum à facturer"}, "CH_FR": {"mesures de réadaptation AI"},
        "QC": {"ALD", "programme de médicaments gratuits", "exemption du ticket modérateur"}, "IT": {"esenzione ticket per gravidanza"}, "BR": {"gestante"},
    }.items()},
}
# What a reader took out in wave 3 of build round 5 (package pools-places). The reviews add to the reviews above: a key of both tables keeps the
# values of both.
REVIEWED_OUT_WAVE_3 = {
    # ---- the lists of wave 3 (changes M05 and S09), read by hand on 2026-11-27 (en, fr, es in full; de, it, pt and the country lists: the ----
    # values that the checks flagged and a sample). Out: a refusal that is no sanction (a visa, a permit), a body, a civil or a tax matter, a
    # sanction that an employer also gives (blâme), a bare word (surety, caution, fianza, signalement), a value that needs a continuation, the
    # name of an offence in a flag, a sentence, a hospital admission without the topic word, a prosecution witness (crown witness), an officer.
    ("en", "administrative_sanction_or_proceeding"): {"visa refusal", "visa cancellation", "benefit overpayment recovery", "firearms certificate refused",
                                                      "tax investigation", "disciplinary proceedings"},
    ("en", "security_or_supervision_measure"): {"restraining orders", "restraining order against him", "restraining order against her", "surety"},
    ("en", "suspicion_or_watchlist_flag"): {"suspected of involvement", "arrested on suspicion", "detained on suspicion", "suspected of fraud",
                                            "money laundering flag", "fraud alert", "blacklisted"},
    ("en", "protected_witness_or_informant_status"): {"CI", "crown witness", "protected person", "state witness", "state's witness"},  # the last: also a status of immigration and of guardianship
    # a psychiatric observation or treatment by order is an entry of the list of psychiatric care (MENTAL_HEALTH)
    ("BE", "security_or_supervision_measure"): {"mise en observation"}, ("IT", "security_or_supervision_measure"): {"trattamento sanitario obbligatorio"},
    ("fr", "administrative_sanction_or_proceeding"): {"refus de visa", "refus de renouvellement du titre de séjour", "chambre disciplinaire", "conseil de discipline",
                                                      "blâme", "avertissement disciplinaire", "mise en demeure", "contrôle fiscal", "redressement fiscal",
                                                      "faillite personnelle", "procédure disciplinaire", "poursuites disciplinaires", "enquête disciplinaire"},
    ("fr", "security_or_supervision_measure"): {"caution", "mise à l'isolement", "hospitalisation d'office", "travail d'intérêt général",
                                                "sursis avec mise à l'épreuve"},
    ("fr", "suspicion_or_watchlist_flag"): {"signalement", "personne ciblée", "articles de presse défavorables", "sous contrôle judiciaire", "alerte fraude",
                                            "liste noire"},
    ("fr", "protected_witness_or_informant_status"): {"témoin de la Couronne", "indic"},
    ("es", "administrative_sanction_or_proceeding"): {"orden de desalojo", "sin antecedentes penales", "medida cautelar", "denegación de residencia",
                                                      "denegación del permiso de armas", "cancelación del visado", "expediente de reintegro de prestaciones",
                                                      "suspensión de la prestación por cobro indebido", "expediente disciplinario",
                                                      "procedimiento disciplinario"},
    ("es", "security_or_supervision_measure"): {"fianza", "caución", "internamiento forzoso", "tratamiento de desintoxicación obligatorio", "suspensión de la pena",
                                                "suspensión condicional de la pena"},
    ("es", "suspicion_or_watchlist_flag"): {"antecedentes de fraude", "alerta de fraude", "lista negra"},
    ("es", "protected_witness_or_informant_status"): {"agente encubierto", "colaborador", "colaboradora", "reubicado", "reubicada"},
    ("de", "administrative_sanction_or_proceeding"): {"Ablehnung des Aufenthaltstitels", "Rückforderungsbescheid", "Unterbringungsverfahren",
                                                      "Disziplinarverfahren"},
    ("de", "security_or_supervision_measure"): {"Bewährungshelfer", "Weisungen", "Kaution", "Bürgschaft", "Sicherheitsleistung", "Fluchtgefahr", "Wiederholungsgefahr",
                                                "Unterbringung", "Zwangsbehandlung", "Entziehungsanstalt", "Alkoholkontrolle", "Wohnungszuweisung",
                                                "Kontaktverbot zur Ex-Partnerin", "Untersuchungshaft auf Bewährung", "Hausverbot", "einstweilige Verfügung"},
    ("de", "suspicion_or_watchlist_flag"): {"Betrugsverdacht", "Geldwäscheverdacht", "Betrugswarnung", "Warnliste", "Schwarze Liste"},
    ("de", "traffic_offence_or_driving_ban"): {"Fahrverbot von einem Monat", "Ausweisentzug"},
    ("de", "protected_witness_or_informant_status"): {"verdeckter Ermittler", "verdeckte Ermittlerin", "Anonymität", "Hinweisgeber", "Hinweisgeberin", "Sperrvermerk",
                                                      "Whistleblower", "Whistleblowerin", "Aussteiger", "Aussteigerin", "Zeuge der Anklage"},
    ("it", "administrative_sanction_or_proceeding"): {"diniego del permesso di soggiorno", "diniego di rinnovo del permesso di soggiorno", "accertamento fiscale",
                                                      "cartella esattoriale", "procedimento disciplinare", "censura disciplinare", "verbale di accertamento",
                                                      "istruttoria dell'Antitrust", "revoca del reddito di cittadinanza", "inserimento nella lista di sorveglianza"},
    ("it", "security_or_supervision_measure"): {"cauzione", "ricovero in REMS", "divieto di avvicinamento alla ex moglie", "sospensione condizionale della pena",
                                                "trattamento sanitario obbligatorio", "sospensione condizionale"},
    ("it", "suspicion_or_watchlist_flag"): {"segnalazione per sospetta frode", "persona informata dei fatti", "segnalazione", "accertamenti in corso",
                                            "fascicolo aperto", "notizie negative sulla stampa", "sanzioni internazionali", "lista nera"},
    ("it", "protected_witness_or_informant_status"): {"agente sotto copertura", "whistleblower", "sotto protezione", "confidente", "identità di copertura",
                                                      "identità segreta"},
    ("pt", "administrative_sanction_or_proceeding"): {"recusa de renovação da autorização de residência", "recusa de licença de porte de arma", "internamento administrativo",
                                                      "processo disciplinar", "processo administrativo disciplinar", "processo de averiguações",
                                                      "processo de inquérito disciplinar", "processo de averiguação disciplinar", "suspensão de prestações sociais",
                                                      "cancelamento do visto", "auto de notícia", "processo de execução fiscal", "processo de inspeção",
                                                      "notificação para pagamento de coima", "cancelamento da inscrição", "suspensão do registo"},
    ("pt", "security_or_supervision_measure"): {"fiança", "caução", "internamento compulsivo", "sursis", "tratamento compulsivo", "tratamento obrigatório",
                                                "proibição de frequentar"},
    ("pt", "suspicion_or_watchlist_flag"): {"suspeito de terrorismo", "suspeita de terrorismo", "alerta de fraude", "envolvido", "envolvida", "sinalizado",
                                            "sinalizada", "notícias adversas", "lista negra", "alerta de segurança", "notícias desfavoráveis",
                                            "suspeita de branqueamento", "correspondência positiva"},
    ("pt", "protected_witness_or_informant_status"): {"agente infiltrado", "agente infiltrada", "testemunha de coroa", "testemunha protegido"},
    ("GB", "administrative_sanction_or_proceeding"): {"Youth Rehabilitation Order"}, ("GB", "security_or_supervision_measure"): {"suspended sentence order"},
    ("CA", "security_or_supervision_measure"): {"conditional sentence order"}, ("FR", "security_or_supervision_measure"): {"sursis avec mise à l'épreuve", "SME"},
    ("CO", "security_or_supervision_measure"): {"caución", "suspensión condicional de la ejecución de la pena"},
    ("DE", "security_or_supervision_measure"): {"Bewährungshelfer", "Bewährungshelferin", "Hausverbot"},
    ("DE", "administrative_sanction_or_proceeding"): {"Unterbringungsbefehl"},
    ("PT", "security_or_supervision_measure"): {"caução", "internamento"}, ("BR", "security_or_supervision_measure"): {"sursis"},
    # ---- the fix round of wave 3 (2026-11-27): the reading of a second reader, and the Italian, Portuguese and country lists read in full. Out: a
    # matter of tax, of a civil court or of an employer (a bare disciplinary proceeding: the class text gives it to OCCUPATION), what every new
    # driver has (a probationary licence, the points system itself), a routine check for a licence, a suit by the person, a body or a helper, a
    # value with a duration, a bare word, a wrong form, and a term that also stands in a list of another class (a default at a bank: INCOME).
    ("en", "traffic_offence_or_driving_ban"): {"excess alcohol"}, ("fr", "traffic_offence_or_driving_ban"): {"permis à points"},
    ("it", "traffic_offence_or_driving_ban"): {"fermo amministrativo", "fermo amministrativo del veicolo", "accertamenti psicofisici",
                                               "sospensione della patente per 3 mesi", "squalificato dalla guida"},
    ("pt", "traffic_offence_or_driving_ban"): {"exame psicotécnico", "avaliação psicológica obrigatória", "registo de infrações"},
    ("pt", "crime_victim_status"): {"vítima de negligência"},
    ("US", "administrative_sanction_or_proceeding"): {"gag order", "terrorist watchlist", "OFAC sanctions"},
    ("US", "security_or_supervision_measure"): {"civil commitment"}, ("IE", "security_or_supervision_measure"): {"Garda vetting disclosure"},
    ("AU", "administrative_sanction_or_proceeding"): {"visa cancellation"},
    ("FR", "administrative_sanction_or_proceeding"): {"liquidation judiciaire", "interdiction bancaire"},
    ("BE", "traffic_offence_or_driving_ban"): {"permis à points", "retrait de 4 points", "perception immédiate"},  # Belgium has no points system
    ("CH_FR", "administrative_sanction_or_proceeding"): {"mise sous curatelle", "interdiction d'périmètre", "non-entrée en matière", "renvoi",
                                                         "non-renouvellement du permis"},
    ("CH_FR", "security_or_supervision_measure"): {"traitement ambulatoire", "règles de conduite"},
    ("CH_FR", "traffic_offence_or_driving_ban"): {"avertissement"},
    ("QC", "administrative_sanction_or_proceeding"): {"ordonnance de interdiction de contact", "ordonnance de sauvegarde"},
    ("QC", "security_or_supervision_measure"): {"ordonnance de ne pas faire"},
    ("QC", "traffic_offence_or_driving_ban"): {"antidémarreur", "suspension de 90 jours"},
    ("ES", "administrative_sanction_or_proceeding"): {"devolución", "expediente disciplinario"},
    ("MX", "administrative_sanction_or_proceeding"): {"juicio de amparo"}, ("MX", "security_or_supervision_measure"): {"garantía económica"},
    ("MX", "traffic_offence_or_driving_ban"): {"arresto administrativo de 36 horas"},
    ("AR", "security_or_supervision_measure"): {"botón antipánico"},  # the device of the protected person
    ("CO", "administrative_sanction_or_proceeding"): {"suspensión provisional", "proceso disciplinario", "investigación disciplinaria"},
    ("AT", "security_or_supervision_measure"): {"Weisung"}, ("AT", "traffic_offence_or_driving_ban"): {"Probeführerschein", "Vormerksystem"},
    ("CH_DE", "traffic_offence_or_driving_ban"): {"Führerausweis auf Probe"}, ("IT", "traffic_offence_or_driving_ban"): {"fermo amministrativo del veicolo"},
    ("PT", "administrative_sanction_or_proceeding"): {"inquérito"}, ("BR", "administrative_sanction_or_proceeding"): {"processo administrativo disciplinar"},
    # ---- the lead's decisions of gate G2 (2026-11-27, package pools-places), by list ----
    # A device with another first meaning; a hysterectomy is no contraception method.
    ("en", "medical_device_or_implant"): {"coil"}, ("pt", "contraception_or_fertility_treatment"): {"histerectomia"},
    # A generic word for an addict names no substance (answer A2: an addict can be a gambler).
    ("en", "addiction_or_dependence"): {"addict"}, ("es", "addiction_or_dependence"): {"adicto", "adicta"},
    # MENTAL_HEALTH only for a term with a psych or mental word, a named psychotherapy method or a psychiatric admission: a bare setting, a
    # level of care without the topic and assisted living are none.
    ("en", "psychotherapy_or_psychiatric_care"): {"individual therapy", "partial hospitalization program"},
    ("fr", "psychotherapy_or_psychiatric_care"): {"thérapie individuelle"}, ("de", "psychotherapy_or_psychiatric_care"): {"Einzeltherapie"},
    ("es", "psychotherapy_or_psychiatric_care"): {"hospitalización parcial", "unidad de hospitalización breve"},
    ("US", "psychotherapy_or_psychiatric_care"): {"partial hospitalization program", "intensive outpatient program"},
    ("IE", "psychotherapy_or_psychiatric_care"): {"voluntary admission", "approved centre"},
    ("BE", "psychotherapy_or_psychiatric_care"): {"initiative d'habitation protégée"}, ("AR", "psychotherapy_or_psychiatric_care"): {"casa de medio camino"},
    ("BR", "psychotherapy_or_psychiatric_care"): {"Residência Terapêutica"},
    # A directive or a donor status: no free wish in words and no register (the free negated forms: the check _directive).
    ("DE", "care_directive_or_donor_status"): {"Reanimation nicht gewünscht"}, ("PT", "care_directive_or_donor_status"): {"Registo Nacional de Não Dadores"},
    # A named benefit is INCOME only: no employment status and no public body. A status of a worker is no benefit.
    ("DE", "employment_status"): {"Bürgergeld", "Arbeitslosengeld"}, ("de", "employment_status"): {"Hartz IV"}, ("AT", "employment_status"): {"Notstandshilfe"},
    ("PT", "employment_status"): {"subsídio de desemprego"}, ("CA", "public_body_name"): {"Ontario Disability Support Program", "Ontario Works"},
    ("BE", "benefit_received"): {"chômage temporaire", "congé parental"}, ("AT", "benefit_received"): {"Bildungskarenz"},
    ("IT", "benefit_received"): {"Cassa integrazione"}, ("ES", "benefit_received"): {"ERTE"},
    # A plan or an accommodation for special needs names the need: a plan, a status, or a measure of teaching or of exams. Out: the bare name
    # of a tool, a helper or a room (reader, calcolatrice, small room: the word has another first meaning), what every pupil can have (an oral
    # exam, a break rule, a leave from study), a therapy (its own list), a programme for gifted pupils, a committee, an office, a fund, a
    # data collection, and a disability card (the list of official degrees holds it).
    **{(scope, "special_needs_plan_or_accommodation"): names for scope, names in {
        "en": {"reader", "scribe", "small room", "word processor", "prompter", "note-taker", "lecture recordings", "large print", "coloured overlays", "rest breaks"},
        "fr": {"lecteur", "ordinateur portable", "salle séparée"}, "es": {"examen oral"},
        "de": {"Vorleser", "Pausenregelung", "Beurlaubung vom Studium", "Assistenzkraft"},
        "it": {"calcolatrice", "lettore", "lettore e scrivano", "sintesi vocale", "tabelle e mappe concettuali"},
        "pt": {"ledor", "transcritor", "uso de calculadora", "turma reduzida", "assistente de ensino"},
        "IE": {"Reader", "Scribe", "assistive technology grant", "Fund for Students with Disabilities"},
        "AU": {"Nationally Consistent Collection of Data", "NCCD", "Student Support Group", "Program for Students with Disabilities", "PSD"},
        "CA": {"IPRC", "Identification, Placement and Review Committee", "Safety Plan", "Student Accessibility Services"},
        "FR": {"PIAL"}, "BE": {"protocole d'accord", "rapport d'inscription"}, "CH_FR": {"logopédie", "psychomotricité", "accompagnant"},
        "QC": {"service d'accueil et d'accompagnement des étudiants en situation de handicap"}, "ES": {"PT"},
        "MX": {"aptitudes sobresalientes", "sombra"}, "AR": {"Certificado Único de Discapacidad", "CUD", "Equipo de Orientación Escolar"},
        "CO": {"talentos excepcionales", "capacidades excepcionales", "discapacidad", "DUA", "Diseño Universal para el Aprendizaje", "modelo educativo flexible"},
        "DE": {"Schwerbehindertenausweis"}, "AT": {"Legasthenie-Erlass"},
        "CH_DE": {"Logopädie", "Psychomotorik-Therapie", "Deutsch als Zweitsprache", "Begabtenförderung", "Dispensation", "Schulische Standortgespräche"},
        "PT": {"equipa multidisciplinar de apoio à educação inclusiva", "EMAEI", "Centro de Apoio à Aprendizagem", "CAA", "medidas universais"},
        "BR": {"educação inclusiva"},
    }.items()},
    # ---- package places-2 of build round 5 (item C9, decision 21 of gate G3): the short strata of six health lists were asked again on
    # 2026-11-27 (results/logs/v2_build/places-2/ask_strata.py), and one reader read every new value (from memory, no source). Out: a value that
    # a list of another class holds or that belongs there (a chromosome syndrome, a speech, a sensory or a cognitive impairment, a developmental
    # delay: disability_or_impairment; a medicine class), a need of a school that is no condition, two facts in one value, a bare drink word, a
    # measure whose carriers hold the fact outside the span, a free negation, a clause, a word of one country in a list of the language, and a
    # self-help group that the reader cannot confirm as active in the country. The reason of each value: results/logs/v2_build/places-2/review_1.json
    # and review_2.json (the second ask, with the held values in the prompt).
    ("fr", "drug_use"): {"benzodiazépines"},
    ("es", "alcohol_use"): {"cerveza", "vino"},
    ("fr", "self_harm_or_suicidality"): {"surveillance rapprochée"},
    ("es", "self_harm_or_suicidality"): {"riesgo suicidario", "autolisis"},
    ("it", "self_harm_or_suicidality"): {"sorveglianza a vista", "intento suicidario", "suicida", "grande sorveglianza"},
    ("pt", "self_harm_or_suicidality"): {"risco autolítico", "tentativa de autoextermínio", "autoextermínio"},
    ("en", "self_harm_or_suicidality"): {"suicide note", "overdose attempt", "ligature risk"},
    ("de", "self_harm_or_suicidality"): {"Suizidprävention"},
    ("en", "care_directive_or_donor_status"): {"POLST", "non-donor"},
    ("es", "care_directive_or_donor_status"): {"DNAR"},
    ("it", "care_directive_or_donor_status"): {"negato il consenso alla donazione"},
    ("fr", "care_directive_or_donor_status"): {"personne de confiance désignée"},
    # Emotional lability is a symptom and no term of the fixed list of MENTAL_HEALTH (taxonomy.CLASS): the blind read of pilot 5 ruled the span
    # 'labilidad emocional' a wrong class (item S11 of batch 5). The same term in Portuguese and Italian leaves with it.
    ("pt", "mental_health_condition"): {"labilidade emocional", "transtorno de jogos eletrónicos", "vício em videojogos", "PHDA", "dislalia", "défice cognitivo", "síndrome de Down",
                                        "trissomia 21", "síndrome do X frágil", "perturbação da linguagem", "transtorno de linguagem",
                                        "atraso global do desenvolvimento", "atraso no desenvolvimento", "necessidades educativas especiais",
                                        "atraso cognitivo"},
    ("en", "mental_health_condition"): {"developmental delay", "global developmental delay", "Down syndrome", "language disorder",
                                        "speech and language disorder", "sensory processing disorder", "neurodivergent", "special educational needs",
                                        "cognitive impairment", "dysphasia", "developmental language disorder", "specific language impairment",
                                        "language processing disorder", "auditory processing disorder", "Fragile X syndrome"},
    ("fr", "mental_health_condition"): {"dysphasie", "trisomie 21", "trouble du langage", "troubles cognitifs", "haut potentiel et TDAH"},
    ("es", "mental_health_condition"): {"labilidad emocional", "discapacidad cognitiva", "trastorno específico del lenguaje", "síndrome de Down", "altas capacidades con TDAH",
                                        "autista", "necesidades educativas especiales por TEA"},
    ("de", "mental_health_condition"): {"Entwicklungsverzögerung", "Down-Syndrom", "Trisomie 21", "Sprachentwicklungsstörung", "Wahrnehmungsstörung",
                                        "Sonderpädagogischer Förderbedarf geistige Entwicklung", "Förderschwerpunkt Lernen",
                                        "Schwerhörigkeit und Lernstörung"},
    ("it", "mental_health_condition"): {"labilità emotiva", "deficit cognitivo", "disabilità cognitiva", "ritardo cognitivo", "disturbo del linguaggio",
                                        "disturbo specifico del linguaggio", "sindrome di Down", "BES", "plusdotazione", "trisomia 21",
                                        "sindrome dell'X fragile"},
    ("CO", "self_help_group_membership"): {"Cocainómanos Anónimos", "SMART Recovery", "Jóvenes de Alcohólicos Anónimos", "Heroinómanos Anónimos"},
    ("AR", "self_help_group_membership"): {"Jóvenes de Alcohólicos Anónimos", "Cruz Azul"},
}
# What the final step before the run of 30,000 sheets took out (item 7; lead check of batch 5, result "pool-edits", and the scan of the step).
REVIEWED_OUT_FINAL_STEP = {
    # A need of care or of support named without its verb is no impairment (item S11 put the verb outside: "needs [help with transfers]"; fix
    # round 1 of batch 5 took out "requires supervision" for the same reason), and a workstation and an interpreter are no impairment either.
    ("en", "disability_or_impairment"): {"full-time care", "help with transfers", "assistance with dressing", "assistance with toileting", "prompting to eat",
                                         "24-hour care", "help with feeding"},
    ("es", "disability_or_impairment"): {"ayuda para las transferencias", "ayuda para vestirse", "ayuda para comer"},
    ("it", "disability_or_impairment"): {"aiuto nei trasferimenti", "assistenza per l'igiene personale", "postazione ergonomica"},
    ("pt", "disability_or_impairment"): {"ajuda nas transferências", "supervisão constante"},
    ("de", "disability_or_impairment"): {"Hilfe beim Transfer", "Hilfe bei der Körperpflege", "Hilfe beim Essen", "Hilfe beim Ankleiden", "Lagerungshilfe",
                                         "Gebärdensprachdolmetscher"},
    ("fr", "disability_or_impairment"): {"aide aux transferts nécessaire", "besoin d'aide pour les repas"},  # the need with its need word
    # A device in the list of diagnoses: "Cochlea-Implantat" is a value of the list of medical_device_or_implant (MEDICAL_PROCEDURE).
    ("de", "diagnosis_or_condition"): {"Cochlea-Implantat"},
    # Two substances in one piece: the find prompt gives each substance its own span.
    ("en", "drug_use"): {"cocaine and alcohol"}, ("it", "drug_use"): {"cocaina e cannabis", "cocaina e alcol"}, ("de", "drug_use"): {"Kokain und Alkohol"},
    # "ocasional" is the frequency of the use ("consumo de [alcohol] ocasional"): the list holds the substance and the whole phrase.
    ("es", "alcohol_use"): {"alcohol ocasional"},
}
for _key, _values in (*REVIEWED_OUT_WAVE_3.items(), *REVIEWED_OUT_FINAL_STEP.items()):
    REVIEWED_OUT[_key] = REVIEWED_OUT.get(_key, set()) | _values
# Field labels removed by hand: language -> label id -> labels. A label must fit every value of its list.
REVIEWED_OUT_LABELS = {
    "en": {
        "date_event": {"Date of event", "Event date", "event_date"},  # says only that something happened: the maker names the event
        "allergy_or_intolerance": {"Food intolerance"},  # "Food intolerance: penicillin"
        # the labels of one stratum: that stratum has labels of its own
        "immigration_status": {"Visa type"}, "vaccination_status": {"Vaccination status"}, "therapy_or_care_service": {"Specialty"},
        "security_clearance_or_military_status": {"Security clearance", "Clearance level"},
        "person_former_name": {"Mother's maiden name"},  # the name of another person: the maker holds this label
        "place_of_birth": {"Country/place of birth"}, "postal_code_us": {"ZIP+4"},  # hold a second value
        "postal_code_ca": {"Code postal"},  # French
        # "Secret key" is the name of the key of a payment provider in its dashboard (API_KEY_TOKEN); a private key of this type has the labels
        # "Private key" and "Age secret key" (gate of wave 2: one label under two classes)
        "one_line_private_key_other_format": {"Secret key"},
        "psychotherapy_or_psychiatric_care": {"Therapy"},  # also the label of the therapies of another class (therapy_or_care_service)
        # the lead's decisions of gate G2: a bare word names no kind of value ("Code: 482915730"); "second code" is a cue of running text; a county
        # is below the first level of its state (a label of district_or_county, class LOCATION)
        "access_code_long": {"Code", "Second code"}, "region_or_state": {"County"},
        # the fix round of wave 3. A state identification card has its own entity type of another class (lead decision C5). The number of a visit
        # lost its other numbers in build round 5 (accession, specimen, prescription, authorisation and referral numbers have their own types),
        # and their labels with them: here and in the lists below. A parking card is no disability card; a bare "Patient" names no reference.
        "driving_licence_us": {"Driver's license or state ID number", "State ID number"},
        "healthcare_visit_number": {"Accession number", "Specimen number", "Sample ID", "Prescription number", "Rx number", "Prescription no.", "Authorisation number",
                                    "Referral number", "Claim number", "accession_number"},
        "disability_card_number": {"Parking card number", "parking_card_number"}, "fhir_patient_reference_id": {"Patient"},
        # the name of one stratum ("Bail conditions: electronic tag"); words that the United States spell in another way (offense, license): one
        # label was left there, so the label id is asked again (LABEL_NOTES)
        "security_or_supervision_measure": {"Bail conditions"}, "traffic_offence_or_driving_ban": {"Driving offence", "Traffic offence", "Licence status"},
    },
    "fr": {
        "date_event": {"Date de l'événement", "date_evenement"},  # says only that something happened: the maker names the event
        "country": {"Pays de naissance"},  # the country of a person is the country of residence; the birth country belongs to place_of_birth
        "mental_health_condition": {"Addiction"},  # the name of one value
        "immigration_status": {"Type de titre de séjour"}, "therapy_or_care_service": {"Spécialité"},
        "procedure_or_surgery/imaging_endoscopy": {"Endoscopie"},  # the name of one kind of examination
        "security_clearance_or_military_status": {"Habilitation"}, "person_alias_nickname": {"Pseudonyme", "Dit"},  # a pen name; fits men only
        "person_former_name": {"Née"}, "place_of_birth": {"Né à", "Née à"},  # fit one sex only
        "postal_code_ch": {"NPA/Localité"},  # holds the town too
        # English names in a list of another language (the language check knows few English words): here and in the lists below
        "flight_booking_reference": {"Booking reference", "Record locator"}, "sepa_creditor_identifier": {"Creditor ID", "Creditor Identifier"},
        "sepa_mandate_reference": {"Mandate reference"}, "transaction_reference": {"Transaction ID"}, "visa_number": {"Visa no."},
        "date_of_birth_written": {"Date de naissance en lettres"},  # no form asks for the birth date "in letters" (sheet reading of round 4)
        # the lead's decisions of gate G2: as in English; an English label; a département is a district (class LOCATION), and "Département" is
        # also the label of a hospital department (therapy_or_care_service: one reviewed label under two classes)
        "access_code_long": {"Second code"}, "totp_seed_or_otpauth_uri": {"secret"}, "identity_document_number_foreign": {"ID no."},
        "meeting_id": {"Meeting ID"}, "region_or_state": {"Département"},
        # the fix round of wave 3: "Fichage" is also the label of a payment default (INCOME); the labels of the other numbers of a patient
        "suspicion_or_watchlist_flag": {"Fichage"}, "fhir_patient_reference_id": {"Patient"},
        # a French form asks the département of a home under this label (makers/pooled.py DISTRICT_LABELS: LOCATION)
        "therapy_or_care_service/subspecialties": {"Département"},
        "healthcare_visit_number": {"Numéro de prélèvement", "N° de prélèvement", "N° d'ordonnance", "Numéro d'ordonnance", "N° de dossier patient", "N° d'échantillon",
                                    "N° de demande d'autorisation", "num_ordonnance"},
    },
    "es": {
        "date_event": {"Fecha del suceso", "Fecha del evento", "fecha_evento"}, "country": {"País de origen"},  # as in French
        "person_family_name": {"Apellido paterno", "Primer apellido"},  # hold one surname; the value holds both
        "mental_health_condition": {"En tratamiento por"}, "disability_or_impairment": {"Grado de dependencia"},  # needs a continuation; holds a degree
        "vaccination_status": {"Estado de vacunación"}, "therapy_or_care_service": {"Especialidad"},
        "security_clearance_or_military_status": {"Habilitación de seguridad"}, "person_former_name": {"Nacida"}, "place_of_birth": {"Nacido en"},
        "flight_booking_reference": {"Record locator"}, "transaction_reference": {"Terminal ID"},
        # the lead's decisions of gate G2: "Dependencia" is the usual label of a government office (public_body_name); a bare word and the cue
        # "second code"; English labels; a province of Spain and of Colombia is a district (class LOCATION)
        "addiction_or_dependence": {"Dependencia"}, "access_code_long": {"Código", "Segundo código"}, "identity_document_number_foreign": {"ID no."},
        "meeting_id": {"Meeting ID"}, "crypto_extended_public_key": {"Extended public key"}, "region_or_state": {"Provincia"},
        # the fix round of wave 3: "Régimen de protección" is also the label of a legal capacity (MARITAL_STATUS); "Víctima de" needs a
        # continuation, and the value holds the word; a setup key of a one-time code is another secret; an English key; the other numbers of a patient
        "protected_witness_or_informant_status": {"Régimen de protección"}, "crime_victim_status": {"Víctima de"},
        # the label of a first-level region of Colombia and of a district of Argentina (makers/pooled.py REGION_LABELS, DISTRICT_LABELS)
        "therapy_or_care_service/specialties": {"Departamento"},
        "app_signing_secret": {"Clave de configuración TOTP"}, "patient_billing_account_number": {"account_number"}, "fhir_patient_reference_id": {"Patient"},
        "healthcare_visit_number": {"Número de receta", "N.º de receta", "Número de autorización", "N.º de autorización", "Número de muestra", "Número de volante",
                                    "Número de siniestro", "N.º de orden", "num_receta"},
    },
    "de": {
        "date_event": {"Datum des Ereignisses", "Ereignisdatum"}, "country": {"Herkunftsland"},  # as in French
        "person_signature_block": {"i. A."},  # only a person who signs for an organisation: the maker holds this cue
        "person_given_name": {"Taufname"},  # the name of a baptism register, not of a form or a file (reading of round 3)
        "gender_or_sex": {"Gechl.", "Sex"}, "mental_health_condition": {"Suchterkrankung"}, "disability_or_impairment": {"Pflegegrad"},  # "Sex" is English
        "date_of_birth_written": {"Datum der Geburt"},  # no label of a German form (dry run of round 3: a custody book)
        "payment_default_status": {"Schufa-Eintrag"},  # a typing error; the name of one value; holds a number; the name of one register
        "immigration_status": {"Aufenthaltstitel"}, "vaccination_status": {"Impfstatus"}, "therapy_or_care_service": {"Fachrichtung", "Fachabteilung"},
        "procedure_or_surgery/imaging_endoscopy": {"Endoskopie"},
        "security_clearance_or_military_status": {"Sicherheitsstufe"},
        "person_alias_nickname": {"Künstlername", "Rufname"},  # a stage name; the given name that a person is called by
        "person_former_name": {"Geborene"},
        "postal_code_de": {"PLZ/Ort", "Postleitzahl und Ort", "PLZ Ort"}, "postal_code_at": {"PLZ/Ort", "Postleitzahl und Ort", "PLZ Ort"},
        "postal_code_ch": {"PLZ/Ort", "Postleitzahl und Ort", "PLZ Ort"},  # hold the town too
        "sepa_creditor_identifier": {"Creditor ID"}, "payment_reference_structured": {"Structured Reference", "Creditor Reference"},
        "po_box": {"Case postale"}, "district_or_county": {"Kanton"},  # French; a canton is a region_or_state
        "bank_account_ch": {"PC-Konto"},  # the postal account of PostFinance; the value is an IBAN of any bank (sheet reading and dry run of round 4)
        "disability_degree_or_care_level": {"Pflegegrad"},  # the name of one scale: "Pflegegrad: GdB 50" (review of wave 2)
        # the lead's decisions of gate G2: the cue "second code", a bare word, English labels; "Betreuung" is also the label of a care service
        # (therapy_or_care_service: one reviewed label under two classes)
        "access_code_long": {"Zweitcode"}, "totp_seed_or_otpauth_uri": {"secret"}, "residence_permit_other_country": {"Residence permit no."},
        "crypto_extended_public_key": {"Extended Public Key"}, "legal_capacity_status": {"Betreuung"},
        # the fix round of wave 3: "Maßnahme" is also the label of a procedure (MEDICAL_PROCEDURE); "Hinweis" is the label of any note; "Region"
        # is the label of a unit below the Land (makers/pooled.py DISTRICT_LABELS: LOCATION); the other numbers of a patient
        "security_or_supervision_measure": {"Maßnahme"}, "suspicion_or_watchlist_flag": {"Hinweis"}, "supranational_area": {"Region"},
        # decision 13 of gate G3: the last four are labels of a visit that the reader of the label recheck doubted (a German hospital writes
        # "Fallnummer" or "Aufnahmenummer"); the type keeps six labels
        "healthcare_visit_number": {"Auftragsnummer", "Probennummer", "Rezeptnummer", "Rezept-Nr.", "Überweisungsnummer", "Genehmigungsnummer", "Eingangsnummer",
                                    "Abrechnungsnummer", "sample_id", "Besuchsnummer", "Besuchs-Nr.", "Episodennummer", "Fallnummer Aufenthalt"},
    },
    "it": {
        "date_event": {"Data dell'evento", "Data evento", "data_evento"},  # as in French
        "email_address_personal": {"PEC"},  # a certified mailbox has an address of a PEC provider, not of a webmail service
        "person_given_name": {"Primo nome", "Nome di battesimo"},  # a copy of "first name"; the name of a baptism register (reading of round 3)
        "gender_or_sex": {"Sex"},  # English
        "mental_health_condition": {"Dipendenza"}, "payment_default_status": {"Segnalazione CRIF", "Segnalazione protesti"},
        "legal_capacity_status": {"Amministrazione di sostegno"},  # the name of one value or of one register
        "immigration_status": {"Titolo di soggiorno"}, "vaccination_status": {"Stato vaccinale"}, "therapy_or_care_service": {"Specialità", "Reparto"},
        "security_clearance_or_military_status": {"Nulla osta di sicurezza"}, "person_alias_nickname": {"Pseudonimo", "Detto"},
        "person_former_name": {"Cognome della madre da nubile"}, "place_of_birth": {"Nato a", "Nata a", "Nato/a il e a"},
        "diagnosis_code": {"Codice ICD-9-CM"},  # another code system
        "flight_booking_reference": {"Booking reference"}, "credit_score": {"Credit score"},
        "sepa_creditor_identifier": {"Creditor ID", "Creditor Identifier", "ICS"},  # ICS is the French name
        "one_line_private_key_other_format": {"Chiave segreta"},  # as "Secret key" in English
        # the name of one value; a yes/no box; the name of a certificate (review of wave 2)
        "self_harm_or_suicidality": {"Tentato suicidio"}, "tobacco_use": {"Fumatore"}, "sick_leave_or_work_incapacity": {"Certificato medico"},
        # the lead's decisions of gate G2: the cue "second code", a bare word, English labels; the label of a province stands over its code (a
        # value of region_or_country_code_in_address_field), not over a region; "Qualifica" is the grade of a job (OCCUPATION) and "Prestazione"
        # a medical service (MEDICAL_PROCEDURE): each was a reviewed label under two classes
        "access_code_long": {"Secondo codice"}, "totp_seed_or_otpauth_uri": {"secret"}, "residence_permit_other_country": {"Residence permit no."},
        "identity_document_number_foreign": {"ID no.", "National ID"}, "meeting_id": {"Meeting ID"}, "crypto_extended_public_key": {"Extended public key"},
        "region_or_state": {"Provincia", "Prov."}, "degree_or_qualification": {"Qualifica"}, "benefit_received": {"Prestazione"},
        # the fix round of wave 3: a province is below the first level, so its labels stand over its name only (district_or_county, LOCATION);
        # an NRE has 15 characters, the prescription numbers of the makers have other shapes; a setup key of a one-time code is another secret;
        # the other numbers of a patient
        "region_or_country_code_in_address_field": {"Provincia", "Prov."}, "prescription_number": {"NRE"}, "app_signing_secret": {"Chiave di configurazione"},
        "healthcare_visit_number": {"Numero ricetta", "N. ricetta", "Numero impegnativa", "Numero prescrizione", "Numero campione", "Numero accettazione",
                                    "Numero autorizzazione", "numero_ricetta", "accession_number"},
    },
    "pt": {
        "date_event": {"Data do evento", "data_evento"}, "country": {"País de origem"},  # as in French
        "mental_health_condition": {"Dependência"}, "nationality_or_citizenship": {"Naturalidade"}, "disability_or_impairment": {"Grau de dependência"},
        "security_clearance_or_military_status": {"Veterano", "Habilitação de segurança"}, "legal_capacity_status": {"Curatela"},  # "Naturalidade" is the place of birth
        "immigration_status": {"Tipo de visto"}, "vaccination_status": {"Estado vacinal"}, "therapy_or_care_service": {"Especialidade"},
        "procedure_or_surgery/imaging_endoscopy": {"Endoscopia"},
        "person_alias_nickname": {"Nome artístico"}, "person_former_name": {"Nome de solteira da mãe"},
        "place_of_birth": {"Freguesia de naturalidade", "Naturalidade (cidade/UF)"}, "city": {"Cidade/UF"}, "street_address_line": {"Avenida"},
        "sepa_creditor_identifier": {"Creditor ID", "ICS"}, "credit_score": {"Credit score"},  # ICS is the French name
        "date_of_birth_numeric": {"DOB"},  # English, on a Portuguese form (sheet reading of round 4)
        "substance_use_treatment": {"Grupo de apoio"},  # a self-help group has its own entity type (review of wave 2)
        # the lead's decisions of gate G2: the cue "second code", a bare word, English labels
        "access_code_long": {"Segundo código"}, "totp_seed_or_otpauth_uri": {"secret"}, "residence_permit_other_country": {"Residence permit no."},
        "meeting_id": {"Meeting ID"}, "crypto_extended_public_key": {"Extended public key"},
        # the fix round of wave 3: a collaboration is the status of an informant only; the European card has its own entity type; the other
        # numbers of a patient
        "protected_witness_or_informant_status": {"Tipo de colaboração"}, "health_id_other_country": {"Cartão europeu de seguro de doença n.º"},
        "fhir_patient_reference_id": {"Patient"},
        "healthcare_visit_number": {"N.º da receita", "Número da receita", "N.º de requisição", "N.º de prescrição", "N.º de amostra", "N.º de autorização",
                                    "N.º de credencial", "N.º da guia de tratamento", "n_receita", "num_requisicao", "Nº da receita", "Nº da guia", "Número da guia",
                                    "Número da senha de autorização", "Nº do pedido de exame", "Nº da amostra", "numero_guia", "prescription_id"},
    },
}
# Carriers removed by hand: language -> pattern over the carrier with its brackets. A form instruction states no fact of a person ("barrare se
# [divorziato/a]"); an arrest with a drug states possession, not use ("fue detenida con [metanfetamina]", review of wave 2). Fix round of wave
# 3: a person who has an order "against" another person is the protected person, not the person under the order ("has a [protective order]
# against"); a value that ends in a participle is no noun ("has a [business licence revoked] on file"; right after "had" or "saw" it reads
# well: "had a [gun permit revoked]"); "lives in [Quebec] City area" and "lives in [Mexico] City" name the town; a move names a second place
# ("zieht von [Berlin] nach Köln"); Mexico City is a federal entity and no state ("en el estado de [Ciudad de México]", an answer of the call
# for carriers with the word of the level: results/logs/v2_build/pools-places/fix/level_carriers.py).
REVIEWED_OUT_CARRIERS = {
    "it": re.compile(r"^(?:barrare|indicare) se\b"), "es": re.compile(r"\bfue detenid[oa] con\b|\bestado de \[Ciudad de México\]"),
    "en": re.compile(r"\b(?:has|had|holds|granted|obtained|got) an? \[[^\]]*\] against$"
                     r"|(?<!had )(?<!saw )\b(?:an?|the) \[[^\]]* (?:revoked|suspended|withdrawn|refused|cancelled)\]|\] City\b"),
    "de": re.compile(r"\bzieht von \["),
}
MIN_LABELS = 2  # per label id
MIN_TYPE_LABELS, MAX_TYPE_LABELS = 4, 10  # field labels of an entity type in a country (an entity type with reviewed labels has 1 or more)
TYPES_PER_CALL = 24
SHARED_PER_CALL = 120  # labels of two or more classes in one call of the judge
SHARED_LABELS = "shared_labels"  # the stratum name of the calls of the judge
MAX_FORMATS_IN_PROMPT = 6
TYPE_LABEL_ROUNDS = 3  # a round asks again the entity types that the checks left with fewer than MIN_TYPE_LABELS labels
CALLS_AT_ONCE = 4  # parallel calls of one round
LABEL_HOLDS_VALUE = re.compile(r"\d{4,}|@|://")
# A piece of a path or the name of a file is no field label ("/users/", "master.key", "keys.txt": the cue words of a taxonomy entry gave them).
PATH_OR_FILE_NAME = re.compile(r"/.*|.*/|[\w-]+\.(?:key|pem|txt|json|env|ppk|pub|cfg|ini|ya?ml)")
# Words that only English has among the six languages: a label of another language that holds one is English ("Name" is also German).
ENGLISH_ONLY = frozenset({
    "number", "of", "birth", "name", "address", "the", "license", "street", "zip", "city", "state", "driver",
    "driving", "passport", "tax", "insurance", "health", "employee", "customer", "phone",
})
TECHNICAL_GROUPS = ("online", "secret")  # systems of every country name these values in English (Login, Token, API key)

SYSTEM = (
    "You build reference lists for a generator of synthetic training documents of a PII detection model. Entries are natural: written as people in "
    "that country really write them in records, forms, letters and chats, with correct local spelling and accents. Every person is invented: never "
    "name a real private person. No duplicates, no explanations."
)
PLACED_RULES = """For each entry give:
- "value": the SHORTEST string that carries the fact, in the form it has as the value of a form field. Cue words, verbs, articles and prepositions stay outside the value (write "asthme", not "de l'asthme"; "Diebstahl", not "wegen Diebstahl"; "CGT", not "syndiqué CGT").
- "sex": "F" when this form is said only of a female person, "M" when only of a male person, "any" otherwise. When the word has a feminine and a masculine form (divorcée / divorcé, enfermera / enfermero, Lehrerin / Lehrer), give two entries, one per form, each with its own carriers.
- "carriers": {carriers} short phrases in {language}. A carrier is a fragment that a writer can copy into the middle of a sentence about one specific person. Mark the value once with square brackets: "souffre d'[asthme]", "wegen [Diebstahls] angeklagt", "is [divorced]", "de nationalité [belge]". Inside the brackets the value may be inflected as the grammar of the phrase needs (case, number, elision); nothing else goes inside the brackets, and the words of the value stand nowhere else in the carrier.
  Each carrier has its own "sex": "F" or "M" when a word outside the brackets agrees with the sex of the person (née, diagnostiquée, afiliado, Patientin), "any" otherwise. Prefer phrases that fit any sex. When the grammar of a carrier fixes the form inside the brackets for every person (de nationalité [française], de confession [juive], de sexe [masculin]), write that form and give the carrier the sex of the persons it fits.
  A carrier has no subject pronoun and no name. It holds no number, date, age, place, organisation or second personal fact. It states the fact of one person; where records do so it may deny, suspect or date it without a date ("no history of [asthma]", "Verdacht auf [Pneumonie]"). Vary the cue words from entry to entry; use the cue words of real records, letters and chats.
  Every word of a carrier is {language}. The examples of this prompt are in several languages: never copy a cue word of another language."""
FIELD_ONLY_RULES = 'For each entry give "value" (the code exactly as a form holds it), "sex": "any" and "carriers": [] (these values stand only in form fields).'


@dataclass(frozen=True)
class Stratum:
    key: str
    ask: str  # what to list
    count: int
    format: str = ""  # the format description of the entity type that every entry of the stratum has
    closed: bool = False  # a finite real-world set: ask for all of it, never scale the count
    field_only: bool = False  # placed entries that stand only in fields: no prose carrier
    labels: str = ""  # set when the entries need field labels of their own: what the field holds
    phrase_only: bool = False  # placed entries that stand only in phrases: their real field holds another value (an amount)
    sex: str = ""  # set when every entry of the stratum fits one sex (F or M): it replaces the sex that the model gave


@dataclass(frozen=True)
class Pool:
    type_id: str
    kind: str  # placed, plain or code
    model: str
    lang: tuple[Stratum, ...] = ()
    country: tuple[Stratum, ...] = ()
    rules: str = ""  # extra rules of this entity type for the prompt
    check: Callable[[str, str], str] | None = None  # (value, stratum key) -> the reason to drop the value, or ""
    scope_check: Callable[[str, str, str], str] | None = None  # (value, stratum key, scope) -> the same, for a border that the country decides
    carriers: int = 2
    names: bool = False  # the values are names: a name may start with an article (le Belge)
    examples: dict[str, str] | None = None  # language -> example carriers; Haiku copies the cue words of examples in another language


def _no_slots(value: str, stratum: str) -> str:
    return "slot" if SLOT.search(value) else ""


# ---- the border between a region (REGION_OR_COUNTRY) and a unit below the first level (LOCATION), decision S05 ----
REGION_LEVEL_STRATUM = REGION_LEVEL.replace(" ", "_")  # the stratum of district_or_county with the units that a form names as the region of a home
PLACE_CODE = re.compile(r"[A-ZÄÖÜ][A-Za-zÄÖÜ]{0,2}")  # OH, NSW, AGU; the Austrian codes have one or two letters (W, St, NÖ)


def _first_level(value: str, stratum: str, scope: str) -> str:
    """The list of region_or_state holds the first level of a state and the larger areas of it, as the gazetteer knows them."""
    return "" if gazetteer.region_of(value, scope) else "below_first_level"


def _below_first_level(value: str, stratum: str, scope: str) -> str:
    """A first-level region is no entry of the stratum of district_or_county with the units below it."""
    return "first_level" if stratum == REGION_LEVEL_STRATUM and gazetteer.region_of(value, scope) else ""


def _place_code(value: str, stratum: str) -> str:
    return "" if PLACE_CODE.fullmatch(value) else "shape"


def _area(value: str, stratum: str) -> str:
    """The list of supranational_area is closed: a name that the gazetteer knows as an area larger than a country."""
    return "" if gazetteer.kind(value) == gazetteer.AREA else "not_an_area"


def list_fault(pool: Pool, value: str, stratum: str, scope: str) -> str:
    """The reason why the checks of a list drop a value, or ""."""
    fault = pool.check(value, stratum) if pool.check else ""
    return fault or (pool.scope_check(value, stratum, scope) if pool.scope_check else "")


def _invented_finance(value: str, stratum: str) -> str:
    return _no_slots(value, stratum) or ("real_brand" if REAL_FINANCE_BRANDS.search(value) else "")


def _slots(allowed: set[str], required: str = "") -> Callable[[str, str], str]:
    def check(value: str, stratum: str) -> str:
        found = SLOT.findall(value)
        if set(found) - allowed or "{" in SLOT.sub("", value) or "}" in SLOT.sub("", value):
            return "unknown_slot"
        return "slot_count" if required and found != [required] else ""
    return check


def _ssid(value: str, stratum: str) -> str:
    found = SLOT.findall(value)
    if set(found) - {"{d}", "{h}", "{a}"} or not found:
        return "unknown_slot"
    if re.search(r"[xX#*?]{3,}", value):
        return "placeholder"  # "SKYxxxxx": a placeholder written out, not a slot
    return "too_long" if len(SLOT.sub("x", value).encode()) > 32 else ""


@functools.cache
def _project_towns() -> tuple[re.Pattern, dict[str, tuple[str, ...]]]:
    """A pattern of the towns of the country pools, and town -> the postal-code shapes of the project countries that have a town of this name."""
    shapes: dict[str, set[str]] = {}
    for country in taxonomy.COUNTRY_KEYS:
        for place in json.loads((COUNTRY_POOLS / f"{country}.json").read_text())["pools"]["place"]:
            shapes.setdefault(place["city"], set()).add(POSTCODE_SHAPE[country])
    towns = "|".join(sorted(map(re.escape, shapes), key=len, reverse=True))
    return re.compile(rf"(?<![\w-])(?:{towns})(?![\w-])"), {town: tuple(sorted(found)) for town, found in shapes.items()}


def in_project_country(address: str) -> bool:
    """True if an address names a town of a project country with a postal code of the shape of that country ("Calle Mayor {n}, 28013 Madrid")."""
    pattern, shapes = _project_towns()
    return any(re.search(rf"(?<![\w-])(?:{shape})(?![\w-])", address) for town in pattern.findall(address) for shape in shapes[town])


def _foreign_address(value: str, stratum: str) -> str:
    fault = _slots({"{n}"}, "{n}")(value, stratum) or ("no_digit" if not re.search(r"\d", value) else "")
    return fault or ("project_country" if in_project_country(value) else "")


# A genetic fact in words holds a word for the gene, the test, the carrier or the inheritance (the border of the class GENETIC_DATA).
GENETIC_WORD = r"(?i)gen[eé]t|\bgen|\bgène|carrier|port(?:eu|ad|at)|träger|mutat|mutac|mutaz|mutaç|h[eé]r[eé]d|erblich|vererb|eredit|\bdna\b|\badn\b|\bdns\b"


# The name of a syndrome is a diagnosis (class text of GENETIC_DATA: "not a hereditary disease named as a diagnosis"); the karyotype is the
# formula or the chromosome term (47,XXY, trisomie 21, délétion 22q11.2). A somatic marker of a tumour is no carrier status of a person.
SYNDROME_WORD = re.compile(r"s[iyí]ndrom", re.IGNORECASE)
TUMOUR_MARKER = re.compile(r"\b(?:HER2|KRAS|NRAS|EGFR|BCR-ABL|BRAF|JAK2)\b")
# The word that states the result of a kinship test, for a text of the six languages without accents ("père biologique" alone states none).
KINSHIP_RESULT_WORD = re.compile(
    r"\d|confirm|conferm|exclu|esclus|ruled out|prove|prouv|provad|provat|probad|disprov|inconclus|\bnot?\b|\bnon\b|\bnao\b|n'est pas|nicht|pratica|pratique"
    r"|demontr|demostr|ecart|etabli|descartad|negativ|positiv|ausgeschlossen|bestatigt|erwiesen|nachgewiesen|wahrscheinlich|accertat|probabil|comprovad",
    re.IGNORECASE)


def _genetic(value: str, stratum: str) -> str:
    patterns = {"hgvs": r"\b[cgmnp]\.\S", "hgvs_further": r"\b[cgmnp]\.\S", "snp": r"\brs\d{2,}\b", "karyotype": r".", "gene_status": r"[A-Z][A-Z0-9-]+",
                "in_words": GENETIC_WORD}
    if not re.search(patterns[stratum], value):
        return "shape"
    if stratum == "karyotype" and SYNDROME_WORD.search(value):
        return "diagnosis"
    return "tumour_marker" if stratum == "gene_status" and TUMOUR_MARKER.search(value) else ""


def _kinship(value: str, stratum: str) -> str:
    if FREE_NEGATION.search(value):
        return "free_negation"
    return "" if KINSHIP_RESULT_WORD.search(wide_kinds.without_accents(value)) else "no_result"


# ---- the borders inside the health family (decision D44), as checks of the lists ----
# An everyday mood word or an unspecific state is no entry of the mental-health list (D44.2: stressed, sad, nervous, tired have no label).
MOOD_WORD = re.compile(
    r"^(?:depressed|anxious|stressed|sad|nervous|tired|low mood|mood swings|irritab\w*|crying spells|hopelessness|emotional distress|loss of appetite|agitation"
    r"|déprime|déprimée?|angoissée?|stressée?|triste|nerveu(?:x|se)|fatiguée?|irritabilité|crise de larmes|perte d'appétit|fatigue psychique|sentiment de désespoir"
    r"|deprimid[oa]|ansios[oa]|estresad[oa]|nervios[oa]|cansad[oa]|irritabilidad|llanto fácil|pérdida de apetito|desesperanza|agitación|bajo estado de ánimo"
    r"|depri|deprimiert|gestresst|traurig|nervös|müde|reizbarkeit|stimmungsschwankungen|weinkrämpfe|appetitlosigkeit|hoffnungslosigkeit|antriebslosigkeit|niedergeschlagenheit"
    r"|depress[oa]|ansios[oa]|stressat[oa]|nervos[oa]|stanc[oa]|irritabilità|crisi di pianto|perdita di appetito|sbalzi d'umore|agitazione|umore basso"
    r"|deprimid[oa]|stressad[oa]|estressad[oa]|cansad[oa]|irritabilidade|crises de choro|perda de apetite|alterações de humor|desesperança|agitação|humor deprimido"
    r"|stress|estrés|estresse|depre|tristeza persistente|apath[yi]e?|apat[ií]a|baja autoestima|low self-esteem|sentimi?entos? de culpa|umore depresso|stato ansioso"
    r"|esgotamento|feelings of worthlessness|memory lapses|trouble de la concentration|dificuldade de concentração|konzentrationsstörungen|erschöpfungszustände)$",
    re.IGNORECASE)
# A word for an addiction to a substance that holds no substance word (wide_kinds.SUBSTANCE_WORD), for a text without accents.
SUBSTANCE_SLANG = re.compile(r"\b(?:AUD|OUD|SUD)\b|(?i:junkie|\baddicts?\b|\badict[oa]s?\b|dependencia quimica|dependente quimic)")
# A sleep problem is a health condition outside the mental-health list (D44.2); Alzheimer's and Parkinson's disease are of chapter G.
SLEEP_OR_NEURO_WORD = re.compile(  # for a text without accents
    r"insomn|insonn|insoni|sleep|schlaf|sommeil|sueno|sonno|\bsono\b|nightmare|cauchemar|albtr[a]um|pesadilla|incub[oi]\b|pesadelo|night terror|terreurs? nocturne"
    r"|terrores? nocturnos?|terror[ei] notturn|alzheimer(?!.*demen)|parkinson(?!.*demen)", re.IGNORECASE)
# The words of an abortion or a pregnancy loss, and of a contraception method or a fertility treatment (not of a state: infertility stays).
ABORTION_WORD = re.compile(
    r"miscarr|fausse couche|\babort|\bivg\b|\bimg\b|\bive\b|interru[pz]|fehlgeburt|schwangerschaftsabbruch|abbruch|stillbirth|stillborn|totgeburt|mort-né|mortinat"
    r"|nati?morto|termination|pregnancy loss|curetag|curettage|raschiamento|legrado", re.IGNORECASE)
BIRTH_CONTROL_WORD = re.compile(
    r"contrace|anticoncep|anticoncez|verhütung|\bpill\b|pilule|píldora|pillola|pílula|\biud\b|\bdiu\b|\bius\b|spirale|stérilet|implant|condom|préservatif"
    r"|preservativ|kondom|vasect|vasekt|sterili[sz]ation|stérilisation|esterilizaci|sterilizzazione|esterilização|laqueadura|ligadura de trompas|tubal ligation"
    r"|ligature des trompes|\bivf\b|\bfiv\b|fivet|icsi|\biui\b|insemin|insémin|kinderwunschbehandlung|künstliche befruchtung|egg freezing|egg donation"
    r"|eizellspende|ovodon|don d'ovocytes|ovarian stimulation|stimulation ovarienne|estimulación ovárica|reproducción asistida|procréation médicalement"
    r"|\bpma\b|procriação medicamente|fertility treatment|tratamiento de fertilidad|tratamento de fertilidade|fecondazione|fecundación|fertilização", re.IGNORECASE)
# A leave from work for a health reason, and the leave around a birth: health facts, no employment status (D44.5).
SICK_LEAVE_WORD = re.compile(
    r"sick|arrêt (?:de travail|maladie)|congé (?:de )?maladie|krank|arbeitsunfähig|baja (?:médica|laboral|por enfermedad)|incapacidad (?:temporal|laboral)"
    r"|licencia médica|malattia|baixa médica|de baixa|atestado|licença médica|afastad[oa]|medical leave|long-term sick|invalid(?:ity|ité|ez|ität)? (?:leave|pension)"
    # the forms that the employment lists of 2026-11-26 still held: an incapacity, a leave or a pension for an invalidity is a health fact
    r"|\bde baja\b|incapacitad|^disabled$|on disability|unable to work|licencia por enfermedad|incapacité de travail|renti[eè]re? AI\b|IV-Rentner|auxílio-doença",
    re.IGNORECASE)
MATERNITY_LEAVE_WORD = re.compile(
    r"maternity leave|congé (?:de )?maternité|mutterschutz|mutterschaftsurlaub|baja (?:por|de) maternidad|licencia (?:por|de) maternidad|maternità|licença[- ]maternidade"
    r"|licença de maternidade", re.IGNORECASE)


def _mental_health(value: str, stratum: str) -> str:
    """The border of the mental-health list: an addiction to a substance has the list of addiction_or_dependence, a sleep problem and a disease
    of chapter G are conditions of another list, self-harm and suicidality have their own list, a mood word is no entry."""
    plain = wide_kinds.without_accents(value)
    if stratum != "behavioural_addiction" and (wide_kinds.SUBSTANCE_WORD.search(plain) or SUBSTANCE_SLANG.search(plain)):
        return "substance"
    if wide_kinds.SELF_HARM.search(plain):
        return "own_list"
    if SLEEP_OR_NEURO_WORD.search(plain):
        return "not_mental_health"
    return "mood_word" if MOOD_WORD.search(value) and not value.isupper() else ""  # SAD is the short form of a disorder


# The forms of a term of the fixed mental-health list that wide_kinds.MENTAL_HEALTH_TERMS (frozen) does not hold, for a text without
# accents: the adjective and the person form of an intellectual, a mental or a learning disability, a psychic or psychosocial disability,
# and other names of a listed condition (borderline, post-traumatic stress in another word order, panic, a coordination disorder = dyspraxia,
# an attention disorder).
MENTAL_HEALTH_FORM = re.compile(
    r"intellect|intelect|intellett|\bmentally|learning disabled|\bmental(?:e|es|i)?\b|geistig behindert|lernbehindert|psychique|psiquic|psichic|psicosocial|psychosocial|psychosozial"
    r"|borderline|post[- ]?traum\w* (?:da )?stress|stress\w* pos[- ]?traum|\bpanic|\bpanik|developmental coordination|trastorno del desarrollo de la coordinacion"
    r"|disturbo della coordinazione|transtorno de coordenacao|trouble de la coordination|koordinationsstorung|aufmerksamkeitsstorung|trouble de l'attention"
    r"|dificultad(?:es)? de aprendizaje|difficolta di apprendimento", re.IGNORECASE)


def _not_mental_health(value: str, stratum: str) -> str:
    """A term of the fixed list of the class MENTAL_HEALTH (wide_kinds.MENTAL_HEALTH_TERMS, or one of its forms of MENTAL_HEALTH_FORM) is an
    entry of the mental-health lists."""
    known = wide_kinds.is_mental_health_term(value) or MENTAL_HEALTH_FORM.search(wide_kinds.without_accents(value))
    return "mental_health" if known else ""


# An aid, a device, a guide dog or a sign language at the start of a value, in the six languages. The find prompt gives "an implant or an aid in
# words (pacemaker, hearing aid)" the class MEDICAL_PROCEDURE and the list of medical_device_or_implant holds the aids, so the bare name is no
# value of the list of disability_or_impairment (HEALTH_CONDITION). The person who uses one is a term of that list: "hearing aid user",
# "Rollstuhlfahrer" (one word), "usuaria de andador" and "personne en fauteuil roulant" (the aid does not stand first).
BARE_AID = re.compile(
    r"(?:walking (?:frame|stick|aid)|zimmer frame|(?:white |long )?cane|rollator|walker|(?:electric |powered? |manual )?wheelchair|crutch(?:es)?|hearing aids?"
    r"|cochlear implant|screen reader|stairlift|mobility (?:scooter|aid)|hoist|communication (?:device|aid)|sign language|prosthesis|prosthetic (?:leg|arm|limb)"
    r"|(?:guide|assistance) dog"
    r"|(?:elektro)?rollstuhl|gehhilfe|gehstock|gehbock|krücken|(?:unterarm)?gehstützen|blindenstock|langstock|blinden(?:führ)?hund|führhund|assistenzhund"
    r"|hörgeräte?|cochlea-implantat|(?:bein|arm)?prothese|treppenlift|toilettenstuhl|gebärdensprache"
    r"|fauteuil (?:roulant|électrique)|déambulateur|cannes?|béquilles?|prothèse|appareils? auditifs?|implant cochléaire|lève-personne|scooter|monte-escalier"
    r"|chien[ -]guide|chien d'assistance|langue des signes"
    r"|silla de ruedas|andador|bastón|muletas?|audífonos?|prótesis|implante coclear|perro (?:guía|de asistencia)|lengua de (?:signos|señas)"
    r"|sedia a rotelle|carrozzina|girello|deambulatore|bastone|stampell[ae]|(?:ausilio|apparecchio) acustico|protesi|impianto cocleare|sollevatore|montascale"
    r"|cane guida|lingua dei segni"
    r"|cadeira de rodas|andarilho|bengala|aparelhos? auditivos?|prótese|cão[ -]guia|língua (?:gestual|de sinais)|libras)(?![\w-])(?! users?\b)", re.IGNORECASE)


def _impairment(value: str, stratum: str) -> str:
    """The check of the list of disability_or_impairment: no term of the mental-health lists (_not_mental_health) and no bare aid (BARE_AID)."""
    return _not_mental_health(value, stratum) or ("aid_or_device" if BARE_AID.match(value) else "")


# A contraception method, a fertility treatment and an abortion are entries of their own lists (HEALTH_CONDITION; the lead's decision B9, option
# A): no entry of the lists of procedures, devices and drugs holds one. The words of BIRTH_CONTROL_WORD without the bare word "implant" (a dental
# or a cochlear implant is a device), and the words of an abortion without the curettage (an act that shows no abortion).
REPRODUCTIVE_ACT = re.compile(
    BIRTH_CONTROL_WORD.pattern.replace("|implant|", "|contraceptive implant|implante? (?:contracepti|anticoncepti|contraceti|subd[eé]rmic)|verhütungsstäbchen"
                                       "|nexplanon|intrauterin|laqueação|")
    + r"|\babort|\bivg\b|\bimg\b|\bive\b|schwangerschaftsabbruch|termination of pregnancy|interru\w+ (?:\w+ )?(?:de grossesse|del embarazo|d[ei] gravidanza|da gravidez)",
    re.IGNORECASE)


def _not_reproductive(value: str, stratum: str) -> str:
    """The border of the lists of procedures, devices and drugs against the lists of contraception, fertility treatment and abortion."""
    return "own_list" if REPRODUCTIVE_ACT.search(value) else ""


SUICIDE_BY_ANOTHER_WORD = re.compile(r"selbstt[oö]tung|freitod", re.IGNORECASE)  # German words that the term list of wide_kinds (frozen) does not hold


def _cause_of_death(value: str, stratum: str) -> str:
    """A term of the fixed list of the class MENTAL_HEALTH is MENTAL_HEALTH in every use (the kind prompt and wide_kinds: "the words of the span
    decide"), also as the cause of a death: a suicide and a dementia are entries of the mental-health lists only (the lead's decision B11)."""
    plain = wide_kinds.without_accents(value)
    return "mental_health" if wide_kinds.is_mental_health_term(value) or wide_kinds.SELF_HARM.search(plain) or SUICIDE_BY_ANOTHER_WORD.search(plain) else ""


# A fixed negated term is a status of its own and stays (no apto, non idoneo, do not resuscitate, Not For Resuscitation, paternity not excluded).
# A free negated form is the negation of another entry: the class rule keeps the negation word outside the span (not an organ donor, not the
# biological father, not medically cleared).
FREE_NEGATION = re.compile(r"^(?:not (?!for resuscitation)|n'est pas |no es |nicht (?:der|die|das) |non è |não é |no donante|não doador)", re.IGNORECASE)
# The bare word for an accident at work or on the way to work names an event, not a status of a person (the class text gives an event word
# alone no label). The recognised accident is a status and stays (accident du travail reconnu, Arbeitsunfall anerkannt).
BARE_ACCIDENT = re.compile(
    r"accident (?:du|de) (?:travail|trajet)|accident (?:non )?professionnel|accidente (?:de trabajo|laboral|en trayecto|in itinere)|arbeitsunfall|wegeunfall"
    r"|(?:nicht)?berufsunfall|infortunio (?:sul lavoro|in itinere)|acidente de trabalho", re.IGNORECASE)


# ---- the lists of CRIMINAL_RECORD that are no charge and no conviction (changes M05 and S09) ----
# The status word of a victim, and the words of what is no offence against the person: a property offence that a person suffered has no label
# (class text), and an accident is no offence.
VICTIM_WORD = re.compile(
    r"victim|survivor|battered|victime|rescap|survivant|femme battue|v[ií]ctima|sobreviviente|superviviente|maltratad|opfer|geschädigt|überlebend|vittima"
    r"|sopravvissut|vítima|sobrevivente", re.IGNORECASE)
NOT_AGAINST_THE_PERSON = re.compile(
    r"theft|fraud|scam|burglar|robber|blackmail|extortion|financial|bullying|\bvol\b|escroquer|cambriol|arnaque|chantage|extorsion|racket|\brobo|estafa|hurto"
    r"|extorsi|chantaje|diebstahl|betrug|einbruch|erpress|\braub|mobbing|furto|truffa|rapina|estorsion|ricatt|bullismo|roubo|\bburla|extors|chantagem"
    r"|accident|unfall|accidente|incidente|acidente|sinistro", re.IGNORECASE)
WITNESS_WORD = re.compile(
    r"witness|informant|informer|témoin|indicat(?:eur|rice)|informat(?:eur|rice)|repenti|testigo|informante|arrepentid|zeug[ei]|v-mann|v-person|testimon|pentit"
    r"|collaborator[ei] di giustizia|testemunha|informador|delator", re.IGNORECASE)
PARKING_OR_AMOUNT = re.compile(
    r"parking|stationnement|aparcamiento|estacionamiento|falschpark|parkverstoß|parcheggio|\bsosta\b|estacionamento|[€$£]|\b(?:eur|euros?|usd|chf)\b", re.IGNORECASE)


# An order to leave the country and a ban on entering it are sanctions of an authority (class text of CRIMINAL_RECORD: a deportation order),
# and the status of a victim of trafficking is the status of a victim: no entry of the list of immigration statuses (NATIONALITY).
REMOVAL_WORD = re.compile(
    r"removal|deport|expuls|expel|entry ban|éloignement|\boqtf\b|quitter le territoire|reconduite|interdiction (?:d'entrée|de retour|du territoire)|expulsi[oó]n"
    r"|prohibición de entrada|abschieb|abgeschoben|ausweisung|ausgewiesen|einreise(?:verbot|sperre)|aufenthaltsverbot|landesverweis|ausschaff|espulsion|espuls[oa]"
    r"|foglio di via|divieto di (?:re)?ingresso|expulsão|expuls[oa]\b|afastamento coercivo|proibição de entrada", re.IGNORECASE)


def _immigration(value: str, stratum: str) -> str:
    return "criminal_record" if REMOVAL_WORD.search(value) or VICTIM_WORD.search(value) else ""


def _victim(value: str, stratum: str) -> str:
    """The status of a victim names the status and an offence against the person."""
    if not VICTIM_WORD.search(value):
        return "no_status_word"
    return "not_against_the_person" if NOT_AGAINST_THE_PERSON.search(value) else ""


def _measure(value: str, stratum: str) -> str:
    """The border of the lists of sanctions, measures, flags and traffic offences: the status of a victim and of a witness have their own
    lists, a term of the fixed MENTAL_HEALTH list is MENTAL_HEALTH (a psychiatric admission by order of a court), and a parking fine and a
    fine as an amount have no label."""
    if VICTIM_WORD.search(value) or WITNESS_WORD.search(value):
        return "own_list"
    if wide_kinds.is_mental_health_term(value):
        return "mental_health"
    return "parking_or_amount" if PARKING_OR_AMOUNT.search(value) else ""


def _directive(value: str, stratum: str) -> str:
    return "free_negation" if FREE_NEGATION.search(value) else ""


def _reproductive(value: str, stratum: str) -> str:
    """An abortion, a contraception method and a fertility treatment have lists of their own, and a depression after a birth is an entry of
    the mental-health list."""
    if wide_kinds.is_mental_health_term(value):
        return "mental_health"
    return "own_list" if ABORTION_WORD.search(value) or BIRTH_CONTROL_WORD.search(value) else ""


def _at_work(value: str, stratum: str) -> str:
    """A sick leave and a maternity leave are health facts: no employment status."""
    return "health_fact" if SICK_LEAVE_WORD.search(value) or MATERNITY_LEAVE_WORD.search(value) else ""


# The value of a use list holds the status or the substance word: the class text of SUBSTANCE_USE keeps a bare yes or no and the negation word
# outside the span ("Alcohol: no" and "no alcohol" have the span "Alcohol"). A status that is one term stays: non-smoker, no fumadora,
# Nichtraucher, never smoked.
YES_OR_NO = re.compile(r"(?:yes|no|none|oui|non|aucune?|sí|si|ningun[oa]?|ja|nein|keine?|sì|nessun[oa]?|sim|não|nenhuma?)", re.IGNORECASE)
NEGATED_VALUE = re.compile(
    r"^(?:no|not|doesn't|does not|denies|kein(?:e[nmrs]?)?|nicht|sans|ne|n'|pas d[e']|aucune?|sin|ningun[oa]?|senza|nessun[oa]?|non|sem|não|nenhuma?|nega)[ ']"
    r"(?!fumador|fumant|bebedor|consumidor|fumeu|buveu|vapoteu|fumat|bevit|smok|drink)", re.IGNORECASE)
PASSIVE_SMOKING = re.compile(r"passi[fv]|pasiv|second-?hand", re.IGNORECASE)
EXCLUDED_OR_METHOD = re.compile(
    r"ausgeschlossen|excluded|ruled out|descartad|exclue?s?\b|esclus|excluíd|pendaison|hanging|ahorcamiento|impiccagione|enforcamento|erhängen|mit tabletten",
    re.IGNORECASE)


# A sick-pay scheme, a disability pension and an insurance are benefits (the list of benefit_received, class INCOME), not the leave.
SICK_PAY_WORD = re.compile(
    r"benefit|allowance|pension|\bpay\b|payment|insurance|compensation|\bSSDI\b|income protection|indemnit|\brente\b|assurance|salaire|subsidio|pensión|auxílio"
    r"|aposentadoria|salário|geld(?:bezug|versicherung)?\b|(?<!zu)zahlung|-rente\b|rente$|indennità|pensione|subsídio", re.IGNORECASE)


def _use(value: str, stratum: str) -> str:
    """The border of the lists of tobacco, alcohol and drug use: no bare yes or no, no negation word inside the value, no passive smoking, and
    no treatment (it has its own list)."""
    if YES_OR_NO.fullmatch(value):
        return "yes_or_no"
    if NEGATED_VALUE.search(value):
        return "negation"
    if PASSIVE_SMOKING.search(value):
        return "not_a_use"
    return "treatment" if re.search(r"cessation|entwöhnung|programme?\b|programa\b|programm\b", value, re.IGNORECASE) else ""


def _sick_leave(value: str, stratum: str) -> str:
    """A leave around a birth is no sick leave (the list of pregnancy states holds it), and a burnout is an entry of the mental-health list."""
    if MATERNITY_LEAVE_WORD.search(value) or re.search(r"pr[ée]natal|mutterschaft|schwangerschaftsurlaub|maternidad|maternité|maternità|maternidade|maternity",
                                                      value, re.IGNORECASE):
        return "maternity"
    if SICK_PAY_WORD.search(value):
        return "benefit"
    return "mental_health" if wide_kinds.is_mental_health_term(value) else ""


def _self_harm(value: str, stratum: str) -> str:
    """The value is the term alone: a word that excludes the fact stays outside the span, and the detail of a method is no part of it."""
    return "negation_or_method" if EXCLUDED_OR_METHOD.search(value) else ""


# The words of a programme or a service for a substance problem, for a text of the six languages without accents.
ADDICTION_SERVICE_WORD = re.compile(
    r"addict|adic[ct]|adicao|sucht|entzug|entwohn|sevrage|desintox|disintoss|detox|withdrawal|methadon|metadon|nicotin|nikotin|smoking cessation"
    r"|tabac|tabaqu|tabag|raucherentw|alcoo?l|alkohol|drog|\bdrugs?\b|toxicoman|tossicodip|toxicodep|dipendenz|dependencia (?:quimica|alcoolica)|conductas adictivas"
    r"|substance|(?:inpatient|residential|outpatient) rehab\b|fumare|antifumo|\bser\.? ?[dt]\b|comunita terapeutica|comunidade terapeutica|comunidad terapeutica|communaute therapeutique",
    re.IGNORECASE)
# Psychotherapy and psychological or psychiatric care by the names that wide_kinds.PSYCHOTHERAPY and PSYCHIATRIC do not show, for a text
# without accents: the methods, the settings of a psychotherapy (group, family, couple, play), counselling for grief or trauma, the
# psychological care of a person, a crisis team, and the short names of the public mental-health centres (CMP, CSM, CAPS).
PSYCHOLOGICAL_CARE = re.compile(
    r"(?<!neuro)ps[iy]c[oh]{1,2}log|ps[iy]c[oh]{0,2}anal[iy]|\b(?:cbt|tcc|dbt|emdr|cmp|csm|caps)\b|cogniti\w+[- ](?:behaviou?r|comportement|conduct|comportament)"
    r"|(?:cognitive|behaviou?ral|exposure|family|group|couples?|play|talk(?:ing)?) therap|(?:grief|trauma|bereavement) (?:counsel|therap)|crisis team"
    r"|therapie (?:de couple|de groupe|familiale|comportementale)|hypnoth|terapia (?:de grupo|de pareja|familiar|de casal|di coppia|di gruppo|familiare|infantil)"
    r"|(?:familien|gesprachs|gruppen|paar|trauma)therap|centre medico-psychologique", re.IGNORECASE)
# What is no psychotherapy and no psychiatric care, for a text without accents: occupational and creative therapies (MEDICAL_PROCEDURE),
# assisted living, the job of another person (psychiatrist), and a bare word that names no topic (therapy, counselling, a day clinic,
# an analysis, a placement).
NOT_PSYCHIATRIC_CARE = re.compile(
    r"ergotherap|terapia ocupacional|occupational therap|art[- ]therap|arteterap|kunsttherap|music therap|musiktherap|musicoterap|musicotherap|psicomotor|psychomot"
    r"|biofeedback"
    r"|betreutes wohnen|^psychiat(?:er|erin|re|rist)$|^psiquiatra$|^psichiatra$|^psychotherapeut(?:in)?$|^psicolog[oa]$|^psycholog(?:ue|e|in|ist)$"
    r"|^(?:therapy|therapy sessions|therapie|terapia|counsell?ing|analisi|unterbringung|terapia della parola)$"
    r"|^(?:tagesklinik|day hospital|day clinic|hopital de jour|hospital de dia|hospital dia)$", re.IGNORECASE)


def _care_service(value: str, stratum: str) -> str:
    """Psychotherapy, psychological and psychiatric care and a service for a substance problem have lists of their own."""
    plain = wide_kinds.without_accents(value)
    if wide_kinds.is_mental_health_term(value) or wide_kinds.PSYCHOTHERAPY.search(plain) or wide_kinds.PSYCHIATRIC.search(plain) or PSYCHOLOGICAL_CARE.search(plain):
        return "mental_health"
    return "substance" if ADDICTION_SERVICE_WORD.search(plain) else ""


def _psychiatric_care(value: str, stratum: str) -> str:
    """The border of the list of psychotherapy and psychiatric care: a service for a substance problem has its own list (SUBSTANCE_USE), and
    a therapy of another kind, a job and a word without the topic are no entry."""
    plain = wide_kinds.without_accents(value)
    if ADDICTION_SERVICE_WORD.search(plain):
        return "substance"
    return "not_psychiatric" if NOT_PSYCHIATRIC_CARE.search(plain) else ""


# A named benefit is INCOME (class text), also when only a sick or a disabled person receives it: the list of benefit_received holds it.
BENEFIT_WORD = re.compile(
    SICK_PAY_WORD.pattern + r"|allocation|assegno|complemento|entschädigung|ergänzungsleistung|recipient|\bcredit\b|medicaid|medicare|\bBIM\b|\bBPC\b|\bSS[DI]I?\b"
    r"|-rentner|renti[eè]re?\b|\bprogram(?:me|a)?\b", re.IGNORECASE)


def _degree(value: str, stratum: str) -> str:
    """The border of the list of official disability degrees and care levels: a benefit is INCOME, and an intellectual or a psychic
    disability is an entry of the mental-health list."""
    if BENEFIT_WORD.search(value):
        return "benefit"
    return _not_mental_health(value, stratum)


def _administrative(value: str, stratum: str) -> str:
    """The border of the list of administrative health statuses: a benefit is INCOME, and a leave around a birth names its reason (the list
    of pregnancy states holds it)."""
    if BENEFIT_WORD.search(value):
        return "benefit"
    if BARE_ACCIDENT.fullmatch(value):
        return "event_word"
    if FREE_NEGATION.search(value):
        return "free_negation"
    return "maternity" if MATERNITY_LEAVE_WORD.search(value) or re.search(r"maternity|maternité|maternidad|mutterschaft|maternità|maternidade", value, re.IGNORECASE) else ""


def _icd10(value: str, stratum: str) -> str:
    return "" if ICD10.fullmatch(value) else "shape"


def S(key: str, count: int, ask: str, format: str = "", closed: bool = False, field_only: bool = False, labels: str = "",
      phrase_only: bool = False, sex: str = "") -> Stratum:
    return Stratum(key, ask, count, format, closed, field_only, labels, phrase_only, sex)


LABEL_NOTES = {
    "tobacco_use": " (the tobacco use of a person as a status or an amount in words; not a yes/no box)",
    "alcohol_use": " (the alcohol use of a person as a status or an amount in words; not a yes/no box)",
    "drug_use": " (the drug use of a person in words; not a yes/no box)",
    "sick_leave_or_work_incapacity": " (the leave or the incapacity as a word; not its dates)",
    "kinship_test_result": " (the result of the test in words)",
    "care_directive_or_donor_status": " (the directive or the donor status as a term; not a yes/no box)",
    "family_composition": " (the family status as a word: single parent, large family; not the number of children)",
    "gender_identity": " (the identity term, not the pronouns)",
    "political_party_membership": " (the party)",
    "trade_union_membership": " (the union)",
    "offence_or_charge": " (the offence)",
    # decision 13 of gate G3: the first German answer held the English key "Sex", and the label id is asked again
    "gender_or_sex": " (the sex or the gender as a word; every label in the language of the list: outside English never 'Sex' or 'Gender')",
    # fix round of wave 3: the labels that the first answers gave named the numbers that left the type, or held a word that one country spells
    # in another way
    "healthcare_visit_number": " (the number of the visit, the encounter, the episode or the stay itself; never the label of an accession, specimen, order, "
                               "prescription, authorisation, referral, claim or patient-file number: these numbers have their own types)",
    "fhir_patient_reference_id": " (every label names the patient: 'Patient reference', 'patient_id'; never the bare word 'Patient')",
    # these types hold several numbers, and the maker picks the label that names the number it made (makers/government.py NUMBER_LABELS): the
    # general rule of the prompt (a label is right for every format) gave no label for some of the numbers
    "order_accession_specimen_or_report_number": " (four numbers: give two or more labels for each of them, each label naming one number: the accession "
                                                 "number, the specimen or sample number, the order number of the laboratory, the number of the report)",
    "imaging_study_identifier": " (two numbers: give labels for each of them, each label naming one: the accession number of the study, the study instance UID)",
    "health_authorisation_or_referral_number": " (two numbers: give labels for each of them, each label naming one: the prior authorisation number, the "
                                               "referral number; never a claim number)",
    "traffic_offence_or_driving_ban": " (the offence or the measure against the driving licence; in English use only words that the United States and Britain "
                                      "spell alike: no 'offence', 'offense', 'licence' or 'license')",
}
INVENTED = "Invented but realistic names: no real organisation, no given name with a surname of a person inside the name."
ISO_CODES = "ISO 3166-1 alpha-3 codes of the countries most often written in forms of these countries (FRA, DEU, USA, MAR)"
WORLD = (
    ("europe", "the countries of Europe, also the small ones"),
    ("africa_middle_east", "the countries of Africa and the Middle East"),
    ("asia_oceania", "the countries of Asia and Oceania"),
    ("americas", "the countries of North, Central and South America and the Caribbean"),
)

POOLS: tuple[Pool, ...] = (
    # ---- names and places ----
    Pool("person_alias_nickname", "placed", HAIKU, lang=(
        S("diminutive_female", 40, "diminutives and pet forms of female given names that family and friends use (Lulu, Conchi, Susi, Bea)", "diminutive", sex="F"),
        S("diminutive_male", 40, "diminutives and pet forms of male given names that family and friends use (Juanito, Pepe, Sepp, Tom)", "diminutive", sex="M"),
        S("alias", 40, "aliases of the kind that police and court texts give after 'alias' or 'a.k.a.', made from a trait, a trade or a place (El Flaco, Big Tony, "
          "le Belge)", "alias in a police text"),
        S("chat", 40, "nicknames that friends, team mates and colleagues use in chats, made from a surname or a habit (Tommo, Smithy, Schmiddi)", "nickname in a chat"),
        S("trait", 45, "nicknames from a look, a character trait, a hobby or an origin that neighbours, class mates and club members use, in the feminine and "
          "in the masculine form where the language has both (Shorty, Ginger, la Rubia, el Rubio, la Grande, der Lange)", "nickname in a chat"),
    ), names=True, rules="The value is the nickname alone. Carriers name the nickname as the name a person goes by. Only nicknames that people of the countries "
       "named above use in this language: an example of this prompt in another language is no entry. Sex of an entry: 'M' when the nickname is a male name, "
       "a masculine word or has a masculine article (Big Dave, El Flaco, Gordo, il Tedesco, der Lange, Dicker), 'F' when it is a female name, a feminine "
       "word or has a feminine article (La Flaca, Gorda, die Lange), 'any' only when women and men bear the same form (Smithy, Careca).", examples={
        "en": "'known as [Tommo]', 'alias [Big Tony]', 'goes by [Bea]'", "fr": "'dite [Lulu]', 'alias [le Belge]', 'surnommé [Jojo]'",
        "es": "'alias [El Flaco]', 'conocida como [Conchi]', 'apodado [Pepe]'", "de": "'genannt [Sepp]', 'alias [der Lange]', 'Spitzname [Susi]'",
        "it": "'detto [Sasà]', 'alias [il Tedesco]', 'conosciuta come [Titti]'", "pt": "'conhecido como [Zé]', 'alias [o Alemão]', 'apelidada de [Bia]'"}),
    Pool("postal_address_other_country", "plain", HAIKU, check=_foreign_address, lang=(
        S("netherlands", 15, "postal addresses in the Netherlands", "NL"),
        S("poland", 15, "postal addresses in Poland", "PL"),
        S("morocco", 15, "postal addresses in Morocco", "MA"),
        S("other_europe", 30, "postal addresses in other European countries outside this list: United Kingdom, Ireland, France, Belgium, Switzerland, Spain, Germany, "
          "Austria, Italy, Portugal (for example Romania, Greece, Sweden, Denmark, Czechia, Hungary, Croatia, Luxembourg, Türkiye, Ukraine)"),
        S("other_world", 30, "postal addresses in countries outside Europe that residents of these countries often come from or move to, never in the United States, "
          "Canada, Australia, Mexico, Argentina, Colombia or Brazil (for example Algeria, Tunisia, Senegal, India, China, the Philippines, Japan, South Africa, Chile, Peru)"),
        S("north_east_europe", 30, "postal addresses in the Nordic, Baltic and Balkan countries and in Central Europe (Norway, Finland, Iceland, Estonia, Latvia, "
          "Lithuania, Slovakia, Slovenia, Serbia, Bosnia and Herzegovina, Albania, Bulgaria, Cyprus, Malta)"),
        S("further_world", 30, "postal addresses in further countries of Asia, Africa, the Middle East, Latin America and Oceania (Vietnam, Thailand, South Korea, "
          "Pakistan, Lebanon, Israel, Egypt, Nigeria, Kenya, Ghana, Ecuador, Venezuela, Cuba, the Dominican Republic, Uruguay, New Zealand)"),
    ), rules="Each entry is one address in one line, as written in that country, in Latin script: street line with {n} in place of the house number (exactly once), "
             "the real postal code and the town: 'ul. Długa {n}, 31-147 Kraków', 'Keizersgracht {n}, 1015 CS Amsterdam'. Ordinary streets, not famous ones. No country name. "
             "The street keeps the street word and the word order of its country (ulica, gatan, utca, Road, Street, Calle, Sokak; the French form in Morocco, "
             "Algeria, Tunisia and Lebanon): never translate the street word or the street name into the language of this list (wrong: 'Rua Mall Road', 'Rue "
             "Sukhumvit', 'Hauptstraße' in Budapest, 'Via Ibn Rochd', 'Calle Ibn Batouta'). Only the town may bear its name in the language of this list."),
    Pool("district_or_county", "plain", HAIKU, check=_no_slots, scope_check=_below_first_level, country=(
        S("county", 55, "real counties, districts or the like: the administrative level between the town and the state or region, written with the local head word "
          "where people write one (Cook County, Landkreis Göttingen, comarca del Bierzo, arrondissement de Dinant)"),
        S("quarter", 55, "real neighbourhoods and quarters of the large and mid-size cities, written with the local head word where people write one (colonia Roma Norte, "
          "bairro Pinheiros, quartier de la Croix-Rousse, Stadtteil Ehrenfeld, Brooklyn Heights)"),
        S("part", 55, "real municipality parts, boroughs, numbered city districts, parishes and hamlets (freguesia de Arroios, 11e arrondissement, Bezirk Neukölln, "
          "frazione di Sant'Andrea, localidad de Suba, London Borough of Camden)"),
        S(REGION_LEVEL_STRATUM, 110, "the units below the first level of this country that a form or an address names as the region of a home: the départements, the "
          "counties, the provinces of a region, the administrative regions of a province, the metropolitan counties and city regions (Haute-Savoie, Kent, "
          "Sevilla, Montérégie, Greater Manchester); an empty list where forms name only the first level", closed=True),
    ), rules="Each entry is a place name alone. No town or state after it."),
    Pool("region_or_state", "placed", HAIKU, scope_check=_first_level, country=(
        S("names", 110, "the names of the units of the first level of this country (states, provinces, regions, Länder, cantons, autonomous communities), as people "
          "write them in an address or name them as where they live: every unit. Never a unit below the first level (a département, a county, a province "
          "of a region)", closed=True),
        S("further_names", 60, "further units of the first level and larger areas of this country that a list of the main level leaves out: the capital district, "
          "the nations of a union, autonomous cities, the large historic or language areas (District of Columbia, Scotland, Ceuta, Suisse romande, Patagonia); an "
          "empty list if there are none", closed=True),
    ), rules="Carriers name the unit as the place where a person lives or comes from, with the right preposition and article outside the brackets: 'en [Bretagne]', "
             "'im Bundesland [Sachsen]', 'from the state of [Ohio]'."),
    Pool("region_or_country_code_in_address_field", "placed", HAIKU, check=_place_code, country=(
        S("codes", 110, "the official letter codes of the states, provinces, regions or cantons of this country as addresses and forms write them (OH, QC, VD, RM, SP, "
          "NSW), only where such letter codes are in real use in this country; an empty list if there are none", closed=True, field_only=True),
    ), lang=(S("iso", 60, ISO_CODES, "ISO code in a form", closed=True, field_only=True),)),
    Pool("supranational_area", "placed", HAIKU, check=_area, lang=(
        S("areas", 45, "the areas larger than a country by the names that this language uses: the continents and their large parts (Europe, Latin America, the "
          "Middle East, Scandinavia, the Balkans, the Maghreb, the Caribbean), and the unions of states with their usual short forms (European Union, EU, "
          "Schengen area, Eurozone, European Economic Area, Benelux, Mercosur)", closed=True),
    ), rules="Carriers name the area as a place where a person lives, stays, travels, moves or may reside or work, with the right preposition and article outside "
             "the brackets: 'travels within the [European Union]', 'hors de l'[espace Schengen]', 'lebt seit Jahren in [Lateinamerika]'. Never the area as a body "
             "(the EU decided), never inside the name of a law, a programme or an institution, never an adjective (European)."),
    Pool("country", "placed", HAIKU, lang=tuple(
        S(key, 60, f"{ask}, by the name that this language uses", "name", closed=True) for key, ask in WORLD
    ),
        rules="Carriers name the country as a place where a person lives, stays, moves to or was (never as a nationality), with the right preposition and article "
              "outside the brackets: 'vit en [France]', 'in der [Schweiz] wohnhaft', 'moved to [Portugal]'."),
    Pool("security_question_answer", "placed", HAIKU, lang=(
        S("pet", 40, "names of a first pet (dog, cat, rabbit, horse) that are not given names of people", "first pet"),
        S("school", 40, "invented names of a first school, as a person would type them (Escuela San Isidro, Grundschule am Lindenhof)", "first school"),
        S("car", 40, "makes and models of a first car that people of these countries drove in the last 40 years (Opel Corsa, Renault Clio)", "first car"),
        S("word", 40, "memorable words: an ordinary noun such as a favourite dish, flower, hobby, colour or season, one word, lower case", "memorable word"),
    ), rules="The value is the answer to a security question of an account. It is never the given name or the surname of a person. Every carrier names the security "
             "question, the secret answer or the memorable word in words, so that a reader knows that the value is such an answer. Never a plain statement about "
             "the pet, the school or the car.", examples={
        "en": "'answer to the security question is [Opel Corsa]', 'memorable word [sunflower]', 'security answer (first pet): [Biscuit]'",
        "fr": "'réponse secrète : [Biscotte]', 'mot mémorable : [tournesol]', 'réponse à la question de sécurité (première voiture) : [Opel Corsa]'",
        "es": "'respuesta secreta: [Canela]', 'palabra memorable: [girasol]', 'respuesta a la pregunta de seguridad (primer coche): [Opel Corsa]'",
        "de": "'Sicherheitsfrage (erstes Haustier): [Rex]', 'Merkwort: [Sonnenblume]', 'Antwort auf die Sicherheitsfrage: [Opel Corsa]'",
        "it": "'risposta segreta: [Briciola]', 'parola memorabile: [girasole]', 'risposta alla domanda di sicurezza (prima auto): [Opel Corsa]'",
        "pt": "'resposta secreta: [Bolinha]', 'palavra memorável: [girassol]', 'resposta à pergunta de segurança (primeiro carro): [Opel Corsa]'"}),
    # ---- demographic ----
    Pool("gender_or_sex", "placed", SONNET, carriers=3, lang=(
        S("values", 30, "the values of a sex or gender field: the words that forms and records use (adjective and noun forms), the one-letter and short codes of forms "
          "of these countries, and the third options (non-binary, diverse, X, intersex, other)", closed=True),
    ), rules="Carriers are the fixed demographic phrases of records, without an age: 'de sexe [féminin]', 'sex: [F]', 'Geschlecht [divers]', 'patient, [male]'. An "
             "empty answer (not stated, prefer not to say) is no entry. Only grammatically correct forms; no gender identity terms (trans, genderfluid): they have their own list."),
    Pool("gender_identity", "placed", SONNET, lang=(
        S("terms", 30, "gender identity terms said of a person: formal and community words (trans man, femme transgenre, nicht-binär, genderfluid, agender, cisgender)", closed=True),
        S("pronouns", 12, "stated pronoun sets as people write them in a profile or a signature (they/them, she/her, iel, elle/la), with the neopronouns in real use",
          "stated pronouns", closed=True, labels="the pronouns that a person states for themselves"),
    ), rules="Carriers are explicit identity statements: 'identifies as [non-binary]', 's'identifie comme [femme transgenre]', 'pronouns: [they/them]'."),
    Pool("nationality_or_citizenship", "placed", SONNET, lang=tuple(
        S(key, 60, f"the nationality adjectives of {ask}, as the value of a nationality field", closed=True) for key, ask in WORLD
    ) + (S("codes", 60, ISO_CODES + ", as the value of a nationality field", "form code", closed=True, field_only=True),),
        rules="Carriers state the citizenship of a person with the words nationality, citizen, citizenship or passport in this language: 'de nationalité [belge]', "
              "'[deutsche] Staatsangehörigkeit', 'ciudadano [mexicano]', '[Italian] citizen'. Never origin or descent. In French, Spanish, Italian and Portuguese the feminine adjective after the noun "
              "(de nationalité française, de nacionalidad española, di cittadinanza italiana, de nacionalidade portuguesa) is said of a person of any sex: "
              "give the entry of the feminine form the sex 'any', with one carrier of that kind (sex 'any') and one with a feminine person noun (citoyenne "
              "[française], sex 'F'). The masculine form is its own entry of sex 'M' (citoyen [français], ciudadano [mexicano])."),
    Pool("immigration_status", "placed", SONNET, check=_immigration, lang=(
        S("general", 40, "immigration and residence statuses of a person in general words, formal and colloquial (asylum seeker, refugee, undocumented, permanent resident, "
          "stateless, naturalised, sans-papiers, Geduldeter, refugiado)"),
        S("procedure", 45, "statuses of a person in an asylum, residence, naturalisation or removal procedure, as case files and letters state them (asylum "
          "application pending, rejected asylum seeker, appeal lodged, subsidiary protection, temporary protection, tolerated stay, under a removal order, "
          "awaiting a residence card, overstayer)"),
        S("grounds", 45, "residence statuses named by the ground of the stay, as registers and HR files state them (family reunification, spouse of a citizen, "
          "international student, seasonal worker, posted worker, cross-border commuter, au pair, EU citizen with free movement, long-term resident, "
          "humanitarian stay, dual national, returnee)"),
        S("outcomes", 45, "immigration statuses that state the outcome or the history of a stay, as social, school and police files state them (naturalised "
          "citizen, regularised, deported, voluntary returnee, former refugee, second-generation immigrant, unaccompanied minor, expired visa, under an "
          "entry ban, resettled refugee)"),
        S("work_study", 45, "immigration statuses tied to work, study or training, in general words that hold in every one of these countries (work permit "
          "holder, highly skilled migrant, intra-company transferee, visiting researcher, working holiday maker, job-seeker permit, self-employed "
          "permit, trainee, exchange student, volunteer visa)"),
    ), country=(
        S("official", 30, "official names and usual short names of the visas, residence permits and immigration statuses of this country, as files and letters name "
          "them (Skilled Worker visa, Duldung, titre de séjour pluriannuel, green card holder, permesso di soggiorno scaduto, Settled Status)", closed=True,
          labels="the visa, the residence permit or the official immigration status of a person"),
    )),
    Pool("ethnic_origin", "placed", SONNET, lang=(
        S("europe_mena", 40, "ethnic origins of Europe, North Africa and the Middle East, also minorities (Kurdish, maghrébine, Roma, Sinti, Berber, Basque)"),
        S("africa_asia", 40, "ethnic origins of Sub-Saharan Africa and Asia, peoples and regions (Tamil, Hmong, Yoruba, Somali, Pashtun, Han)"),
        S("americas_racial", 40, "ethnic origins of the Americas and Oceania with their indigenous peoples, and the racial terms that records of these countries state "
          "(Black, mixed race, afrodescendiente, indígena, mestizo, Māori, Mapuche)"),
        S("communities", 45, "further ethnic origins: the peoples and regional origins of the countries that the migrant communities of these countries come from, and "
          "smaller peoples of Europe, Asia and Africa that ordinary lists leave out (Kabyle, Hazara, Igbo, Amhara, Rohingya, Chechen, Assyrian)"),
        S("minorities", 45, "indigenous peoples and national minorities by name: of Russia and Central Asia, of South-East Asia, of China and India, of the Sahel and "
          "the Horn of Africa, of the Andes and the Amazon (Tatar, Uyghur, Karen, Tuareg, Oromo, Aymara, Guaraní)"),
    ), rules="Carriers state the origin with the words origin, descent, background, ethnic or race in this language: 'of [Kurdish] origin', 'd'origine [maghrébine]', "
             "'[kurdischer] Herkunft'. Never nationality or citizenship."),
    Pool("ethnicity_census_category", "placed", SONNET, country=(
        S("official", 40, "the answer options of the ethnicity, race or Indigenous status question on the census and on official forms of this country, in the exact "
          "official wording, and the short forms that records use for them", closed=True),
    ), rules="Carriers show the category as the recorded answer of one person: 'ethnic group recorded as [White Irish]', 'raça/cor: [parda]'. No empty answers (not stated, refused)."),
    Pool("language_spoken", "placed", SONNET, lang=(
        S("europe", 45, "names of the languages of Europe, also regional and minority languages"),
        S("africa_middle_east", 45, "names of the languages of Africa and the Middle East"),
        S("asia_americas", 45, "names of the languages of Asia, Oceania and the indigenous peoples of the Americas, and of sign languages"),
        S("communities", 45, "further languages that people of these countries state as their mother tongue and that general lists leave out: languages of large "
          "migrant communities, creoles, and dialects or regional varieties that people name as their language (Haitian Creole, Swiss German, Sylheti, Cape Verdean "
          "Creole, Plattdeutsch)"),
        S("further", 45, "further named languages: of India and Pakistan beyond the largest, of Indonesia and the Philippines, of Nigeria, Ethiopia and the Congo, of "
          "the Caucasus and Central Asia, of the Andes and Mesoamerica (Marathi, Telugu, Cebuano, Igbo, Oromo, Lingala, Georgian, Uzbek, Aymara, Nahuatl)"),
    ), rules="Carriers state the language as the native or home language of a person, or as the language an interpreter is needed for: 'langue maternelle : [arabe]', "
             "'Muttersprache [Türkisch]', 'interpreter needed: [Tigrinya]'. Never a language skill level or the language of a document."),
    Pool("religion_or_belief", "placed", SONNET, lang=(
        S("major", 40, "the large religions and their denominations, as the word for a believer or the adjective said of a person (Muslim, catholique, evangelisch, "
          "protestante, ortodosso, espírita)"),
        S("small", 40, "smaller communities and movements, philosophical beliefs and non-belief (Jehovah's Witness, humanist, atheist, agnostic, Sikh, Baha'i, vegan for "
          "ethical reasons)"),
        S("register", 30, "the forms and codes that registers, payrolls, hospitals and schools of these countries hold in a religion field (römisch-katholisch, rk, ev, "
          "konfessionslos, sans religion, C of E, RC)"),
    ), rules="Carriers state the belief of a person with the words religion, faith, confession, practising, converted: 'de confession [juive]', 'practising "
             "[Muslim]'. An empty answer (none, not stated) is no entry."),
    Pool("political_party_membership", "placed", SONNET, country=(
        S("parties", 35, "the real political parties of this country, national and regional, of today and of the last 40 years: the full name and the abbreviation as two "
          "entries where both are in use", closed=True),
        S("opinions", 20, "words for the political opinion or tendency of a private person (socialiste, monarchist, Peronista, anarchist, far-right)",
          labels="the political opinion or tendency of a person, in a word"),
    ), rules="The value is the party or the term alone. Carriers state the membership, support or vote of a private person: 'member of the [Green Party]', 'afiliado al "
             "[PSOE]', '[CDU]-Mitglied', 'militant [socialiste]'."),
    Pool("trade_union_membership", "placed", SONNET, lang=(
        S("payslip", 10, "generic terms that show the union membership of the person on a payslip or in a staff record without naming the union (union dues, union "
          "subscription, cotisation syndicale, Gewerkschaftsbeitrag, cuota sindical, union member)", "payslip line", phrase_only=True),
    ), country=(
        S("unions", 35, "the real trade unions, confederations and professional unions of this country: the full name and the abbreviation as two entries where both are "
          "in use", closed=True),
    ), rules="The value is the union or the term alone. Carriers state the membership of a person: 'syndiqué [CGT]', '[ver.di]-Mitglied', 'afiliada a [CCOO]', "
             "'member of [Unite]', '[union dues] deducted'. Never the role of another person (a union representative who comes to a meeting)."),
    Pool("sexual_orientation_term", "placed", SONNET, carriers=3, lang=(
        S("terms", 35, "explicit terms for the sexual orientation of a person, formal, clinical and everyday, no slurs (gay, lesbisch, homosexuel, bisexual, asexual, "
          "pansexual, queer, hétéro, MSM)", closed=True),
    )),
    # ---- health ----
    Pool("diagnosis_or_condition", "placed", SONNET, lang=(
        S("cardio_metabolic", 40, "diagnoses of the heart, the vessels, the metabolism and the hormones"),
        S("respiratory_infectious", 40, "diagnoses of the lungs and infectious diseases, also the stigmatised ones (HIV, hepatitis C, tuberculosis, sexually transmitted infections)"),
        S("cancer_blood", 40, "cancers by organ and stage words, and diseases of the blood"),
        S("neuro_senses", 40, "diagnoses of the nervous system, the eyes and the ears"),
        S("musculoskeletal_skin", 40, "diagnoses of bones, joints and muscles, injuries and fractures, and skin diseases"),
        S("digestive_urogenital", 40, "diagnoses of the digestive system, the kidneys, the urinary tract and the genital organs"),
        S("symptoms", 40, "symptoms and complaints as patients and clinicians note them, also colloquial words (chest pain, vertiges, Rückenschmerzen, mareos)",
          labels="a symptom or a complaint of a person"),
        S("shorthand", 40, "abbreviations and shorthand of diagnoses that charts and discharge letters of these countries use (HTA, BPCO, DT2, COPD, KHK, AVC), and rare diseases"),
    ), check=_not_mental_health,
        rules="No mental-health conditions, no allergies, no pregnancy states: they have their own lists. One carrier in three may deny or suspect the condition."),
    Pool("disability_or_impairment", "placed", SONNET, check=_impairment, lang=(
        S("terms", 40, "disabilities and impairments said of a person, in the person-first and the adjective forms (wheelchair user, malvoyant, gehörlos, hipoacúsica, "
          "amputee, sordomudo)"),
        S("records", 40, "the phrases that records, school files and HR files use for a functional limitation of a person (registered blind, mobilité réduite, "
          "hard of hearing, Gehbehinderung, movilidad reducida, non-verbal)"),
        S("support_plans", 40, "further impairments named in support plans, school files and occupational-health notes: speech, motor and chronic-illness "
          "impairments, and partial loss of sight or hearing"),
        S("named", 40, "disabilities by the name of the condition, as disability files, school files and benefit claims state them (cerebral palsy, spina bifida, "
          "Down syndrome, muscular dystrophy, deafblindness, acquired brain injury, short stature)"),
        S("functional", 40, "functional descriptions of a disability in care assessments and workplace adjustments, as a short term (non-ambulatory, "
          "limited hand function, legally blind, profoundly deaf, sign language user, unable to climb stairs, reduced stamina)"),
    ), rules="No mental-health condition, no learning disorder, no autism and no intellectual disability: they have the list of mental_health_condition. No "
             "official degree and no care level: they have their own list. No aid and no device alone (walking frame, hearing aid, white cane, sign "
             "language): they have the list of medical_device_or_implant; the person who uses one is a term (wheelchair user, hearing aid user). No need "
             "of care or of support alone (help with transfers, full-time care)."),
    # The fixed list of the class MENTAL_HEALTH (decision D44.2). Label space v2 took out of the v1 list: the addictions to a substance (list
    # addiction_or_dependence), self-harm and suicidality (their own list), sleep problems and the diseases of chapter G (list of diagnoses),
    # and the mood words (no entry). It took in the terms of the fixed list that the lists of diagnoses and of disabilities held (the stratum
    # learning_developmental). The strata behavioural_addiction and learning_developmental were filled by code on 2026-11-26
    # (results/logs/v2_build/pools-health/migrate_pools.py); a rebuild asks them.
    Pool("mental_health_condition", "placed", SONNET, check=_mental_health, lang=(
        S("mood_anxiety", 35, "mood, anxiety and stress-related disorders"),
        S("psychotic_developmental", 35, "psychotic, personality, eating and neurodevelopmental disorders and dementias"),
        S("behavioural_addiction", 15, "addictions without a substance, as records name them (pathological gambling, gaming disorder, compulsive buying, internet "
          "addiction, ludopatía, Spielsucht)"),
        S("shorthand", 35, "abbreviations, chart shorthand and everyday words for mental-health conditions (TOC, TDAH, PTSD, Burn-out, Borderline, baby blues)"),
        S("states", 35, "mental-health symptoms and states that records note of a person (panic attacks, flashbacks, dissociation, obsessive thoughts, crise "
          "d'angoisse, Zwangsgedanken)"),
        S("age_rare", 35, "mental-health and behavioural diagnoses of children, adolescents and old people, and rarer disorders (selective mutism, conduct disorder, "
          "delirium, Lewy body dementia, postpartum psychosis, trichotillomania)"),
        S("learning_developmental", 35, "learning disorders, intellectual disability, autism spectrum conditions and ADHD as school, disability and support files "
          "name them (dyslexia, dyscalculia, learning disability, Asperger syndrome, Lernbehinderung, déficience intellectuelle)"),
    ), rules="One carrier in three may deny or suspect the condition. No addiction to tobacco, alcohol or drugs, no self-harm and no suicidality: they have their "
             "own lists. No sleep problem and no everyday mood word (stressed, sad, tired): they are no entry."),
    Pool("pregnancy_or_reproductive_status", "placed", SONNET, check=_reproductive, lang=(
        S("pregnancy", 35, "pregnancy and birth states of a person as records and messages state them (pregnant, enceinte, schwanger, embarazada, postpartum, "
          "breastfeeding, G2P1, twin pregnancy)"),
        S("fertility", 35, "fertility and reproductive-health states of a person (infertility, menopause, perimenopause, polycystic ovaries, endometriosis)",
          labels="a fertility or another reproductive-health state of a person, not a pregnancy"),
    ), rules="The value is the status word or term; a number of weeks or months stays outside. No abortion, no miscarriage, no contraception method and no "
             "fertility treatment: they have their own lists."),
    Pool("allergy_or_intolerance", "placed", SONNET, lang=(
        S("drugs", 40, "drug and medical-material allergies, the allergen as the value (penicillin, sulfamides, AINS, Kontrastmittel, látex)"),
        S("food", 40, "food allergies and intolerances, the allergen as the value (arachides, shellfish, Gluten, frutos secos, lattosio)"),
        S("environment", 40, "environmental and contact allergies, the allergen as the value (pollen, acariens, Nickel, bee venom, pelo de gato)"),
        S("terms", 40, "one-word and fixed terms for an allergy or intolerance and the allergy shorthand of charts (Laktoseintoleranz, hay fever, rhinite allergique, "
          "celiaquía, NKDA, Heuschnupfen)", labels="the allergy or the intolerance of a person as a term, not the allergen"),
        S("more", 30, "further allergens, the allergen as the value: cosmetics and fragrances, trees and plants by species, insects, animals by species, food additives, "
          "anaesthetics and vaccines"),
    ), rules="In the allergen strata the carriers hold the allergy cue outside the brackets: 'allergic to [penicillin]', 'allergie aux [arachides]', 'Allergie gegen [Nickel]'."),
    Pool("diagnosis_code", "code", SONNET, check=_icd10, lang=(
        S("a_e", 45, "ICD-10 codes of the chapters A to E (infections, neoplasms, blood, endocrine and metabolic)"),
        S("f_h", 45, "ICD-10 codes of the chapters F to H (mental, nervous system, eye, ear)"),
        S("i_k", 45, "ICD-10 codes of the chapters I to K (circulatory, respiratory, digestive)"),
        S("l_n", 45, "ICD-10 codes of the chapters L to N (skin, musculoskeletal, genitourinary)"),
        S("o_t", 45, "ICD-10 codes of the chapters O to T (pregnancy, perinatal, congenital, symptoms and findings, injuries)"),
        S("frequent", 45, "the ICD-10 codes most frequent on sick notes and in general-practice records of these countries, with the Z codes in real use"),
    ), rules="Real codes only, in the ICD-10 version that these countries use, at the level of detail that records use (three characters, or with the digits after the "
             "dot). Give each code with its official term in this language."),
    # Label space v2 split the v1 list of genetic_finding by code (results/logs/v2_build/pools-health/migrate_pools.py): its strata hgvs and
    # hgvs_further are the list of gene_variant_hgvs, karyotype the list of karyotype, gene_status the list of carrier_or_predisposition_status.
    Pool("genetic_finding", "placed", SONNET, check=_genetic, lang=(
        S("snp", 35, "SNP genotypes of well-known variants, rs number then the genotype (rs429358 C/T, rs1801133 T/T)", "SNP genotype"),
        S("in_words", 35, "genetic facts of a person in words, without a gene symbol and without a variant notation, as letters, insurance files and messages "
          "state them: each entry holds a word for the gene, the genetic test, the carrier or the inheritance (carrier of a hereditary cancer mutation, "
          "positive predictive genetic test, inconclusive genetic test, variant of uncertain significance, erbliche Veranlagung genetisch bestätigt, mutation "
          "génétique confirmée)"),
    ), rules="Carriers state the finding of one person with the cue words of genetic reports in this language: 'Genotyp [rs429358 C/T]', 'genetic testing "
             "showed a [variant of uncertain significance]'. No disease name alone: a hereditary disease named as a diagnosis is no entry."),
    Pool("gene_variant_hgvs", "placed", SONNET, check=_genetic, lang=(
        S("hgvs", 35, "well-known pathogenic gene variants in HGVS form, gene symbol then the c. or p. notation (BRCA1 c.68_69delAG, CFTR p.Phe508del, HFE p.Cys282Tyr)",
          "variant in HGVS form"),
        S("hgvs_further", 35, "further pathogenic gene variants in HGVS form from many fields of medicine: heart, nerves and muscles, metabolism, blood, eye, "
          "kidney, hearing and drug response (MYBPC3 c.1504C>T, GJB2 c.35delG, TTR p.Val50Met, F5 c.1601G>A, LDLR c.682G>A)", "variant in HGVS form"),
    ), rules="Carriers state the finding of one person with the cue words of genetic reports in this language: '[BRCA1 c.68_69delAG] carrier', 'porteuse de la "
             "mutation [CFTR p.Phe508del]'."),
    Pool("karyotype", "placed", SONNET, check=_genetic, lang=(
        S("karyotype", 35, "karyotype and chromosome findings, as the term of this language or as the formula (trisomie 21, 47,XXY, délétion 22q11.2, translocation "
          "t(9;22))", "karyotype finding"),
    ), rules="Carriers state the finding of one person with the cue words of genetic reports in this language: 'karyotype [47,XXY]', 'caryotype : [trisomie 21]'. "
             "No name of a syndrome (Down syndrome, syndrome de Turner): a syndrome named as a diagnosis is no entry."),
    Pool("carrier_or_predisposition_status", "placed", SONNET, check=_genetic, lang=(
        S("gene_status", 35, "gene findings as reports and letters state them without the HGVS notation: the gene or the named variant with the zygosity or the "
          "result (BRCA2 pathogenic variant, factor V Leiden heterozygous, homozygous HFE C282Y, APOE ε4/ε4, MLH1 mutation)"),
    ), rules="Carriers state the finding of one person with the cue words of genetic reports in this language: '[BRCA2 pathogenic variant] carrier', 'porteuse "
             "d'une [mutation BRCA1]'. Only a variant that the person was born with: no marker of a tumour (HER2, KRAS, EGFR, BRAF, BCR-ABL, JAK2)."),
    Pool("kinship_test_result", "placed", SONNET, check=_kinship, lang=(
        S("results", 30, "results of a paternity, maternity or kinship DNA test of a person as laboratory reports, court files and immigration files state them "
          "(paternity confirmed, paternity excluded, biological father confirmed, not the biological father, full siblings confirmed, paternité exclue, "
          "Vaterschaft praktisch erwiesen, paternidad descartada)"),
    ), rules="The value holds the kinship word and the result word; a probability in per cent may stand inside the value. Carriers name the test: 'DNA test: "
             "[paternity confirmed]', 'test ADN : [paternité exclue]', 'laut Abstammungsgutachten [Vaterschaft ausgeschlossen]'."),
    Pool("vaccination_status", "placed", SONNET, lang=(
        S("vaccines", 40, "vaccinations by disease as vaccination records of these countries name them (MMR, vacuna antitetánica, vaccino antinfluenzale, "
          "FSME-Impfung, vaccin contre la coqueluche)"),
        S("products", 40, "vaccine product names in real use in these countries (Comirnaty, Priorix, Gardasil 9, Infanrix hexa, Prevenar 13)"),
        S("status", 30, "vaccination status phrases of a person (fully vaccinated, non vacciné contre la grippe, ungeimpft, esquema completo, booster received, "
          "Impfschutz unvollständig)", labels="the vaccination status of a person, as a status phrase and not the name of a vaccine"),
        S("schedule", 40, "the vaccinations of the child, adolescent and adult schedules of these countries, by the names and abbreviations that vaccination "
          "booklets and records print (DTPa-IPV-Hib, ROR, dTpa, MenACWY, HPV, BCG, rotavirus, pneumococcal conjugate, shingles)"),
        S("travel_work", 40, "travel, occupational and risk-group vaccinations by the names that travel clinics and occupational-health records write (yellow "
          "fever, typhoid, rabies, hepatitis A, Japanese encephalitis, tick-borne encephalitis, cholera, meningococcal B, mpox)"),
        S("special", 35, "further vaccinations: new, historic and special-risk vaccines and combination vaccines by the names that records write (RSV, "
          "dengue, smallpox, oral polio, pandemic influenza H1N1, adapted COVID-19 booster, anthrax, hepatitis A+B, MMRV)"),
    ), rules="A dose count or a date stays outside the value."),
    Pool("cause_of_death", "placed", SONNET, check=_cause_of_death, lang=(
        S("cardiovascular", 40, "cardiovascular and cerebrovascular causes of death"),
        S("cancer", 40, "cancers as a cause of death, by organ"),
        S("organ_infection", 40, "respiratory and infectious causes of death, organ failures and ends of chronic diseases"),
        S("external", 40, "external causes of death (accident, fall, drowning, overdose) and the fixed wording of death certificates (natural causes, arrêt "
          "cardio-respiratoire, Multiorganversagen); no suicide and no dementia: they have their own lists"),
        S("other", 40, "neurological, digestive, kidney, metabolic and childbirth-related causes of death, and the causes of death of infants and of very old people"),
    ), rules="Carriers state the cause of the death of one person: 'died of [myocardial infarction]', 'décédée des suites d'un [cancer du pancréas]', 'Todesursache: "
             "[Lungenembolie]'."),
    Pool("medication_name", "placed", SONNET, check=_not_reproductive, lang=(
        S("generic_somatic", 40, "generic drug names, as this language writes them, for heart, vessels, metabolism, lungs, stomach, pain and infections", "generic name"),
        S("generic_other", 40, "generic drug names, as this language writes them, for mental health, the nervous system, hormones, cancer, HIV and transplants", "generic name"),
        S("classes", 40, "drug classes and treatment words as charts and patients name them (statins, bêta-bloquants, Antidepressiva, anticoagulantes, insulin, "
          "PrEP, chimio orale); no contraceptive: the list of contraception methods holds it", "class"),
    ), country=(
        S("brands", 40, "brand names of medicines sold in this country, from many fields of medicine (Doliprane, Marcumar, Nolotil, Tachipirina, Ben-u-ron, Dorflex, Tylenol)"),
    ), rules="The value is the drug name alone, without dose or form. Carriers state that one person takes it or was prescribed it: 'takes [metformin]', 'sous "
             "[Doliprane]', 'bekommt [Marcumar]'."),
    Pool("procedure_or_surgery", "placed", SONNET, check=_not_reproductive, lang=(
        S("surgery_ortho_general", 40, "orthopaedic, trauma, abdominal and general surgery operations"),
        S("surgery_other", 40, "heart, vessel, chest, brain, eye, ENT, urological, gynaecological, obstetric, cancer and transplant operations"),
        S("imaging_endoscopy", 40, "imaging and endoscopy examinations, with the body part where records name it (IRM du genou, colonoscopia, Herzecho)",
          labels="an imaging examination or an endoscopy of a person"),
        S("tests_minor", 40, "biopsies, punctures, function tests, minor procedures and dental procedures",
          labels="a diagnostic test or a minor procedure of a person, not an operation"),
        S("shorthand", 40, "abbreviations and shorthand of procedures that charts of these countries use (Hüft-TEP, PTCA, CABG, PTG, TURP, ERCP); no abortion, "
          "no sterilisation and no fertility treatment: they have their own lists",
          labels="a medical procedure of a person of any kind: an operation, an examination or a test"),
    ), rules="Carriers state that the procedure was done on one person or is planned for one person: 'underwent [appendectomy]', 'opéré d'une [hernie inguinale]', "
             "'Zustand nach [Hüft-TEP]'."),
    Pool("therapy_or_care_service", "placed", SONNET, lang=(
        S("therapies", 40, "therapies and courses of treatment (dialysis, chimiothérapie, Strahlentherapie, fisioterapia, logopedia, psychotherapy, oxygen therapy)"),
        S("specialties", 40, "medical specialties and hospital departments that treat a person (oncology, psychiatrie, Nephrologie, cardiología, ematologia)",
          labels="the medical specialty or the hospital department that treats a person"),
        S("clinics", 40, "kinds of clinic, consultation and unit of an appointment line, without the name of an institution (psychiatry outpatient clinic, memory "
          "clinic, consultation douleur, Suchtberatung, unidad de cuidados paliativos)",
          labels="the kind of clinic, consultation or unit that a person attends"),
        S("care", 40, "care and support services for health reasons (home nursing, soins palliatifs, Kurzzeitpflege, hospital de día, assistenza domiciliare, rehab)",
          labels="the care or support service that a person receives for health reasons"),
        S("programmes", 45, "further therapies, programmes and rehabilitation services of referral letters and care plans (cardiac rehabilitation, wound care, nutrition "
          "counselling, smoking cessation, group therapy, pain programme, early intervention)"),
        S("subspecialties", 45, "further medical and care specialties and sub-specialties named in referrals (hand surgery, neonatology, sleep medicine, sexual health, "
          "stoma care, diabetology, podiatry, audiology, orthoptics, clinical genetics)",
          labels="the medical specialty or the hospital department that treats a person"),
    ), check=_care_service,
        rules="Carriers tie the service to one person: 'on [dialysis]', 'seen by [oncology]', 'suivi en [cardiologie]', 'überwiesen an die [Nephrologie]'. No "
              "psychotherapy, no psychiatric care and no addiction service: they have their own lists."),
    Pool("medical_device_or_implant", "placed", SONNET, check=_not_reproductive, lang=(
        S("implants", 35, "implants: heart, vessel, bone and joint, dental, ear, eye, breast and neuro implants; no contraceptive implant and no intrauterine "
          "device: the list of contraception methods holds them"),
        S("devices", 35, "external medical devices that a patient has or wears (hearing aid, CPAP, insulin pump, glucose sensor, stoma bag, catheter, orthosis)"),
        S("aids", 35, "prescribed aids for mobility, vision, breathing and daily living (rollator, limb prosthesis, white cane, compression stockings, nebuliser)"),
        S("shorthand", 35, "abbreviations and shorthand of devices and implants that charts of these countries use (ICD, DAI, PEG-Sonde, PICC, port-à-cath, CGM, VP shunt)"),
        S("more", 45, "further devices of a patient: dental and orthodontic appliances, eye devices, wound, infusion and feeding devices, home monitoring devices and "
          "devices of children"),
        S("precise_types", 45, "further implants and devices by their precise type name, as operation reports and prescriptions name them (drug-eluting stent, "
          "intraocular lens, tibial nail, spinal cord stimulator, tracheostomy tube, nasogastric tube, ankle-foot orthosis)"),
    ), rules="Carriers state that one person has, wears or was fitted with it: 'fitted with a [pacemaker]', 'porteur d'une [prothèse de hanche]', 'Träger eines [Hörgeräts]'."),
    # ---- label space v2: substance use, mental-health care, and the health facts of administration (decision D41.6: planted from lists) ----
    Pool("tobacco_use", "placed", SONNET, check=_use, lang=(
        S("status", 35, "tobacco-use statuses of a person as social histories, intake forms and insurance files state them, in the feminine and the masculine form "
          "where the language has both (smoker, ex-smoker, never smoked, non-smoker, heavy smoker, occasional smoker, fumeuse, Nichtraucherin, exfumador)"),
        S("amount", 35, "the tobacco use of a person with its amount, its frequency or its duration, as clinical notes write it, the number inside the value (20 "
          "cigarettes a day, 1 paquet par jour, 10 Zigaretten/Tag, 30 pack-years, fuma medio paquete al día, smokes socially at weekends)"),
        S("products", 30, "use statuses that name the tobacco or nicotine product (pipe smoker, vapes daily, e-cigarette user, snus user, roll-up smoker, shisha at "
          "weekends, vapoteur, Dampfer, fumador de puros)"),
    ), rules="The value holds the status word or the substance word: never a bare yes, no or none, and no negation word ('Smoker: no' and 'does not smoke' are no "
             "entries; the status terms 'non-smoker' and 'never smoked' are). No nicotine patch, gum or other medicine: a drug by name is a medication. No dependence: an addiction has its own list. One carrier in "
             "three may deny the use."),
    Pool("alcohol_use", "placed", SONNET, check=_use, lang=(
        S("status", 35, "alcohol-use statuses of a person as social histories and intake forms state them, in the feminine and the masculine form where the "
          "language has both (teetotal, abstinent, social drinker, occasional drinker, heavy drinker, drinks daily, trinkt gelegentlich Alkohol, bebedor social, "
          "astemia)"),
        S("amount", 35, "the alcohol use of a person with its amount or its frequency, as clinical notes write it, the number inside the value (2 glasses of wine a "
          "day, 14 units a week, 3 bières par jour, 1 Flasche Wein täglich, dos copas de vino al día, drinks at weekends only)"),
        S("pattern", 30, "risky patterns of alcohol use of a person that are not a diagnosis of dependence (binge drinking at weekends, harmful drinking, drinks to "
          "cope with stress, consommation d'alcool à risque, riskanter Alkoholkonsum, consumo de riesgo de alcohol)"),
    ), rules="The value holds the word for the drink, for alcohol or for the status: never a bare yes, no or none, and no negation word ('Alcohol: no' and 'no "
             "alcohol' are no entries; the status terms 'teetotal' and 'abstinent' are). No dependence and no alcoholism: an addiction has its own list. The carriers state the use of one person as a record does, "
             "never a drink in a story ('had a beer with friends')."),
    Pool("drug_use", "placed", SONNET, check=_use, lang=(
        S("substances", 40, "the use of an illicit or recreational drug by a person, the substance inside the value, as clinical, police and court texts state it "
          "(cannabis use, cocaine use, smokes cannabis daily, consommation de cocaïne, Heroinkonsum, consumo de marihuana, uso di eroina, usuário de crack)"),
        S("status", 35, "drug-use statuses of a person in general words, in the feminine and the masculine form where the language has both (IV drug user, "
          "recreational drug use, former drug user, illicit drug use, drug-free for two years, usager de drogues, Drogenkonsumentin, exconsumidor de drogas)"),
        S("route_frequency", 30, "the drug use of a person with the route or the frequency (injects heroin, snorts cocaine at weekends, daily cannabis smoker, "
          "occasional ecstasy use at parties, poly-drug use, sniffe de la cocaïne, konsumiert täglich Cannabis)"),
    ), rules="The value holds the substance word or the status word: never a bare yes, no or none, and no negation word. Illicit and recreational drugs and misused medicines only; a "
             "medicine that a person takes as prescribed is a medication. No dependence, no addiction and no use disorder: they have their own list. One "
             "carrier in three may deny the use ('denies [illicit drug use]')."),
    Pool("substance_use_treatment", "placed", SONNET, lang=(
        S("programmes", 40, "treatment programmes for a tobacco, alcohol or drug problem of a person (alcohol rehab, detox, inpatient withdrawal, opioid "
          "substitution programme, methadone programme, smoking cessation programme, cure de sevrage, Entzugsbehandlung, Entwöhnungstherapie, programa de "
          "deshabituación, disintossicazione)"),
        S("services", 35, "kinds of service, clinic and counselling that treat a substance problem of a person, without the name of an institution (addiction "
          "clinic, drug and alcohol service, addiction counselling, consultation d'addictologie, Suchtberatung, unidad de conductas adictivas, comunità "
          "terapeutica)"),
    ), country=(
        S("official", 15, "the official names and usual short names of the public addiction services and programmes of this country, as files and letters name "
          "them (CSAPA, SerD, CAPS AD, Suchtberatungsstelle, UCA, CAT, drug and alcohol team)", closed=True),
    ), rules="Programmes and services for tobacco, alcohol and drugs only: nothing for gambling or another addiction without a substance. The value is the "
             "programme or the service, never a drug name alone: methadone, buprenorphine and a nicotine patch by name are medications ('methadone "
             "programme' is an entry, 'methadone' is not). No self-help group: the groups have their own list."),
    # An addiction to tobacco, alcohol or drugs (ICD-10 F10 to F19): the substance part of the stratum "addiction" of the v1 list of
    # mental_health_condition, moved by code on 2026-11-26 (results/logs/v2_build/pools-health/migrate_pools.py). An addiction without a
    # substance stays in the list of mental_health_condition (the lead's answer A2).
    Pool("addiction_or_dependence", "placed", SONNET, lang=(
        S("addiction", 35, "addictions to and use disorders of tobacco, alcohol, drugs and medicines (alcohol dependence, opioid use disorder, nicotine dependence, "
          "alcoolisme, Alkoholabhängigkeit, toxicomanía, tossicodipendenza)"),
    ), rules="Only an addiction to a substance: no gambling and no other addiction without a substance. One carrier in three may deny or suspect the condition."),
    Pool("self_help_group_membership", "plain", SONNET, check=_no_slots, country=(
        S("groups", 15, "the real self-help groups and mutual-aid fellowships for people with an alcohol, a drug or a tobacco problem that are active in this "
          "country, by the name that people of this country write in this language (Alcoholics Anonymous, Narcotics Anonymous, SMART Recovery, Blaues Kreuz, "
          "Kreuzbund, Croix Bleue, Vie Libre, Alcohólicos Anónimos, Club Alcologici Territoriali)", closed=True),
    ), rules="Groups of people who have the problem themselves: no group for relatives (Al-Anon), no clinic, no public service, and no group for gambling or "
             "another problem without a substance. The full name, not the abbreviation alone."),
    Pool("psychotherapy_or_psychiatric_care", "placed", SONNET, check=_psychiatric_care, lang=(
        S("therapies", 35, "psychotherapies and psychological treatments of a person (psychotherapy, cognitive behavioural therapy, talking therapy, psychoanalysis, "
          "EMDR, thérapie comportementale, Verhaltenstherapie, tiefenpsychologisch fundierte Psychotherapie, terapia cognitivo-conductual)"),
        S("psychiatric_care", 35, "the psychiatric care of a person: admissions, wards, outpatient and community care, without the name of an institution "
          "(psychiatric admission, psychiatric ward, psychiatric day hospital, community mental health team, crisis team, hospitalisation en psychiatrie, "
          "stationäre psychiatrische Behandlung, ingreso en psiquiatría, ricovero in psichiatria)"),
    ), country=(
        S("official", 15, "the official names and usual short names of the psychiatric and psychotherapeutic services and of the legal forms of a psychiatric "
          "admission of this country (CAMHS, sectioned under the Mental Health Act, CMP, soins sans consentement, Unterbringung nach PsychKG, "
          "sozialpsychiatrischer Dienst, TSO, CSM, CAPS, involuntary hold)", closed=True),
    ), rules="The value is the therapy, the care or the unit alone, in words that name the topic: no diagnosis, no drug name, no name of a clinic or of "
             "another institution, no law, no job (psychiatrist), no bare 'therapy', 'counselling' or 'day hospital', no occupational, art or music therapy "
             "and no service for an addiction. Carriers tie it to one person: 'in [psychotherapy]', 'admitted to a [psychiatric ward]', 'suivie en "
             "[psychiatrie]'."),
    Pool("self_harm_or_suicidality", "placed", SONNET, check=_self_harm, lang=(
        S("terms", 35, "self-harm and suicidality of a person as clinical notes, risk assessments and reports state them (self-harm, suicidal ideation, suicide "
          "attempt, deliberate overdose, suicidal thoughts, tentative de suicide, idées suicidaires, Suizidversuch, Selbstverletzung, autolesiones, ideazione "
          "suicidaria)"),
        S("risk_records", 30, "the phrases of risk assessments, custody records and school safeguarding files for the suicide or self-harm risk of a person (at risk "
          "of suicide, on suicide watch, previous suicide attempt, passive death wish, risque suicidaire élevé, akute Suizidalität, riesgo autolítico, rischio "
          "suicidario)"),
    ), rules="The value is the term alone, without a date, a number or the detail of a method. One carrier in three may deny the fact ('denies [suicidal "
             "thoughts]')."),
    Pool("sick_leave_or_work_incapacity", "placed", SONNET, check=_sick_leave, lang=(
        S("terms", 35, "the words and phrases that state that a person is off work or unfit for work for a health reason, as HR files, payslips, letters and chats "
          "state them, in the feminine and the masculine form where the language has both (on sick leave, signed off sick, off sick, long-term sick, unfit for "
          "work, en arrêt maladie, krankgeschrieben, arbeitsunfähig, de baja médica, in malattia, de baixa médica, atestado médico)"),
    ), country=(
        S("official", 15, "the official names and usual short names of the sick-leave certificates, statuses and sick-pay schemes of this country, as employers "
          "and insurers write them (fit note, statutory sick pay, arrêt de travail, mi-temps thérapeutique, Arbeitsunfähigkeitsbescheinigung, Krankengeld, "
          "incapacidad temporal, certificato di malattia, licença médica, auxílio-doença, short-term disability)", closed=True),
    ), rules="The value is the leave or incapacity word alone, without a date or a number of days and without the illness. Only a leave for a health reason of "
             "the person: no annual leave, no parental leave, no leave to care for a relative."),
    # The stratum "official" of the v1 list of disability_or_impairment, moved by code on 2026-11-26.
    Pool("disability_degree_or_care_level", "placed", SONNET, check=_degree, country=(
        S("official", 30, "official disability statuses, degrees and care levels of this country with real values of their scale (GdB 50, Pflegegrad 3, RQTH, taux "
          "d'incapacité de 80 %, invalidità civile 75%, grado de discapacidad del 65 %, Blue Badge holder, NDIS participant)", closed=True),
    ), rules="The value is the status, the degree or the level: no benefit, pension or allowance by name (they are income), no impairment in words without a "
             "degree (deaf, wheelchair user), no intellectual or psychic disability and no plan of a school."),
    Pool("administrative_health_status", "placed", SONNET, check=_administrative, lang=(
        S("fitness", 35, "fitness verdicts of occupational health, of a medical board or of a driving or sports medical about a person, in the feminine and the "
          "masculine form where the language has both (fit for work, unfit for work, fit with adjustments, temporarily unfit, fit for light duties, apte avec "
          "restrictions, inapte au poste, bedingt tauglich, dienstunfähig, apto con limitaciones, non idoneo alla mansione, inapto temporariamente)"),
    ), country=(
        S("official", 20, "administrative statuses of this country that show a health condition of a person without its name: long-term-illness cover, exemption "
          "from co-payments with its code, medical exemption certificates, a recognised occupational disease or accident, with the real codes where they have "
          "one (ALD 30, ALD exonérante, esenzione 048, medical exemption certificate, isento de taxas moderadoras, schwerwiegend chronisch krank, Befreiung von "
          "der Zuzahlung, enfermedad profesional reconocida)", closed=True),
    ), rules="The value is the verdict or the status alone: it names no diagnosis. A code or a number of the status stands inside the value. No disability "
             "degree and no care level (GdB, Pflegegrad, RQTH): they have their own list. No sick leave and no maternity leave. No benefit, pension or "
             "allowance by name (they are income) and no cover or card that a person without a health condition can have (Medicaid, a medical card)."),
    Pool("special_needs_plan_or_accommodation", "placed", SONNET, lang=(
        S("accommodations", 35, "accommodations that a school, a university or an exam board grants a pupil or a student for a health or learning need, in general "
          "words (extra time in exams, a reader and a scribe, reduced timetable, one-to-one support, tiers temps, Zeitverlängerung bei Prüfungen, adaptación "
          "de acceso, insegnante di sostegno, apoio educativo individual)"),
    ), country=(
        S("official", 20, "the official names and usual abbreviations of the special-needs plans, statuses and support measures of the school system of this "
          "country (IEP, 504 plan, EHCP, SEN support, PAP, PPS, PAI, AESH, Nachteilsausgleich, sonderpädagogischer Förderbedarf, PEI, PDP, ACNEAE, PIAR, AEE, "
          "access arrangements)", closed=True),
    ), rules="The value is the plan, the status or the measure alone: it names no diagnosis. Carriers state that one pupil or student has it: 'has an [EHCP]', "
             "'bénéficie d'un [PAP]', '[Nachteilsausgleich] gewährt'."),
    Pool("sti_or_hiv_status", "placed", SONNET, lang=(
        S("hiv", 30, "HIV statuses of a person as clinical notes, insurance files and messages state them, positive and negative, in the feminine and the masculine "
          "form where the language has both (HIV positive, HIV negative, living with HIV, undetectable viral load, séropositive, VIH negativo, HIV-positiv, "
          "sieronegativo)"),
        S("sti", 35, "statuses and results for a sexually transmitted infection of a person, positive and negative, the infection inside the value (chlamydia "
          "positive, treated for syphilis, tested negative for gonorrhoea, genital herpes, HPV positive, STI screen negative, syphilis traitée, "
          "Chlamydien-positiv, sífilis tratada)"),
    ), rules="The value holds the name of the infection or the word for the status. A negative result is an entry too. No drug name (PrEP and antiretrovirals "
             "are medications)."),
    Pool("abortion_or_miscarriage", "placed", SONNET, lang=(
        S("terms", 30, "abortions, terminations and pregnancy losses of a person as records and messages state them (miscarriage, termination of pregnancy, medical "
          "abortion, stillbirth, fausse couche, IVG, IMG, Fehlgeburt, Schwangerschaftsabbruch, aborto espontáneo, interruzione volontaria di gravidanza)"),
    ), rules="The value is the term alone; a number of weeks or a date stays outside."),
    Pool("contraception_or_fertility_treatment", "placed", SONNET, lang=(
        S("contraception", 30, "contraception methods of a person in words (the pill, IUD, contraceptive implant, vasectomy, sterilisation, pilule contraceptive, "
          "stérilet, Spirale, Verhütungsring, DIU, anticonceptivo oral, pillola anticoncezionale)"),
        S("fertility", 30, "fertility treatments of a person in words (IVF, ICSI, insemination, egg freezing, ovarian stimulation, egg donation, FIV, PMA, "
          "Kinderwunschbehandlung, fecundación in vitro, fecondazione assistita, procriação medicamente assistida)"),
    ), rules="The value is the method or the treatment in words; the brand name of a drug is a medication."),
    Pool("gender_affirming_care", "placed", SONNET, lang=(
        S("care", 30, "the gender-affirming care of a person as clinical letters, insurance files and messages state it (gender-affirming hormone therapy, puberty "
          "blockers, top surgery, facial feminisation surgery, voice therapy for transition, transition hormonale, geschlechtsangleichende Operation, terapia "
          "hormonal de afirmación de género, percorso di affermazione di genere)"),
    ), rules="The value names the care in words that show its purpose; no drug name alone (testosterone or estradiol alone is a medication) and no identity "
             "term (trans woman has its own list)."),
    Pool("care_directive_or_donor_status", "placed", SONNET, check=_directive, lang=(
        S("terms", 25, "the fixed terms for a care directive or a donor status of a person (DNR, DNACPR, do not resuscitate, advance directive, living will, "
          "registered organ donor, organ donation refused, directives anticipées, Patientenverfügung, testamento vital, donatore di organi)", closed=True),
    ), country=(
        S("official", 12, "the official names and usual short names of the care directives, resuscitation orders and organ-donor registrations of this country "
          "(POLST, DNACPR, ReSPECT form, directives anticipées, registre national des refus, Patientenverfügung, Organspendeausweis, voluntades anticipadas, "
          "DAT, diretivas antecipadas de vontade)", closed=True),
    ), rules="Fixed terms only, the term alone. Carriers state that one person has it or is it: '[DNR] order in place', 'registered [organ donor]', "
             "'[Patientenverfügung] liegt vor'."),
    # ---- criminal record, family, work, education, income ----
    Pool("offence_or_charge", "placed", SONNET, lang=(
        S("property", 40, "property and economic offences (theft, fraud, burglary, embezzlement, money laundering, tax evasion)"),
        S("persons", 40, "offences against persons, violent and sexual offences (assault, homicide, stalking, threats, domestic violence)"),
        S("order", 40, "drug, traffic, weapons, public-order, immigration and computer offences (drink driving, drug trafficking, criminal damage, hacking)"),
        S("sentences", 40, "sentences, conviction and criminal-record statuses of a person (suspended sentence, probation, community service, casier judiciaire vierge, "
          "vorbestraft, antecedentes penales, no convictions)", labels="the sentence or the criminal-record status of a person"),
    ), country=(
        S("legal_names", 35, "the legal names of offences in the criminal law of this country and the shorthand that its police and court records use (GBH, DUI, vol "
          "aggravé, gefährliche Körperverletzung, apropiación indebida, lesão corporal, associazione per delinquere)"),
    ), rules="The value is the offence or status term alone. Carriers hold the charge, the conviction or the status of one person: 'charged with [fraud]', 'mis en "
             "examen pour [vol aggravé]', 'wegen [Diebstahls] angeklagt', 'condenado por [estafa]'. Never an offence that the person suffered."),
    # ---- label space v2, wave 3 (M05, S09): the kinds of CRIMINAL_RECORD that are no charge and no conviction ----
    Pool("administrative_sanction_or_proceeding", "placed", SONNET, check=_measure, lang=(
        S("orders", 35, "orders and decisions of an authority against one person that are no conviction: removal, expulsion and deportation orders, entry bans, "
          "a withdrawal or a refusal of a licence or a permit for misconduct (firearm licence revoked, trading licence withdrawn, liquor licence suspended), "
          "an administrative detention, a closure order"),
        S("professional", 35, "sanctions and proceedings of a regulator, a professional body or a court against one person in a regulated trade: struck off the "
          "register, suspended from practice, disqualified as a company director, banned from working with children, disciplinary proceedings before the bar "
          "or the medical council, a ban from managing a company"),
        S("proceedings", 35, "administrative proceedings against one person and their state, as files state them (administrative fine proceedings opened, "
          "under a compliance investigation by the regulator, sanction proceedings pending, stadium ban, exclusion from public tenders, benefit fraud penalty)"),
    ), country=(
        S("official", 25, "the official names and the usual short names of such orders, sanctions and proceedings of an authority in this country, as letters and "
          "files name them (OQTF, interdiction de gérer, Ausweisung, Gewerbeuntersagung, inhabilitación, DASPO, director disqualification, removal order)", closed=True),
    ), rules="The value is the order, the sanction or the proceeding as a term, without a date, a duration, an amount or a file number. Never a criminal charge or "
             "a conviction (their list holds them), never a sanction by an employer (a warning, a suspension from work, a dismissal), never a fine as an amount "
             "and never a parking fine. Never a driving ban or a withdrawal of a driving licence: they have their own list. Carriers state that the measure was "
             "taken against one person: 'was issued a [removal order]', 'fait l'objet d'une [OQTF]', 'gegen ihn wurde eine [Gewerbeuntersagung] verhängt'."),
    Pool("security_or_supervision_measure", "placed", SONNET, check=_measure, lang=(
        S("monitoring", 35, "security and supervision measures against one person: electronic monitoring and tags, house arrest, curfews, reporting duties at a "
          "police station, surrender of the passport, judicial supervision, supervised release"),
        S("orders", 35, "protective and restraining orders against one person, as the files of the restrained person state them: restraining order, non-molestation "
          "order, contact ban, exclusion from the home, stay-away order, stalking protection order"),
        S("conditions", 35, "conditions of bail, of a suspended sentence or of a release, and preventive measures: bail conditions, bail with a surety, alcohol "
          "monitoring, preventive detention, remand in custody, a ban on leaving the country, compulsory treatment order of a court"),
    ), country=(
        S("official", 20, "the official names and the usual short names of such measures in the law of this country (contrôle judiciaire, bracelet électronique, "
          "Führungsaufsicht, Sicherungsverwahrung, orden de alejamiento, arresti domiciliari, medida protetiva, GPS tag, AVO, peace bond)", closed=True),
    ), rules="The value is the measure as a term, without a date, a duration or a place. Never an offence, a charge or the sentence itself (prison, a fine, community "
             "service). Carriers state that one person is under the measure: 'is subject to a [restraining order]', 'placé sous [contrôle judiciaire]', 'steht unter "
             "[Führungsaufsicht]', 'cumple [arresto domiciliario]'. Never the person whom an order protects."),
    Pool("suspicion_or_watchlist_flag", "placed", SONNET, check=_measure, lang=(
        S("suspicion", 30, "the words with which a file states that one person is suspected of an offence, without the offence: suspect, person of interest, "
          "prime suspect, tatverdächtig, Beschuldigter, mis en cause, sospechoso, indagato, arguido"),
        S("investigation", 30, "the states of an investigation against one person, without the offence: under investigation, under criminal investigation, "
          "investigation pending, placed under formal investigation, preliminary inquiry opened, wanted by the police, arrest warrant issued"),
        S("watchlist", 30, "hits and flags of one person in a screening or on a list: sanctions list match, on a watch list, on the no-fly list, flagged for "
          "fraud, adverse media hit, fraud marker, Interpol red notice, known to the police"),
    ), rules="The value is the status or the flag as a term. Never the name of an offence, never a conviction, never the flag of a politically exposed person "
             "(a public role), never a negative result of a screening (no hit, no match, cleared). Carriers state the suspicion or the hit about one person: "
             "'is a [person of interest] in the case', 'gilt als [tatverdächtig]', 'fait l'objet d'un [signalement]', 'screening returned a [sanctions list match]'."),
    Pool("traffic_offence_or_driving_ban", "placed", SONNET, check=_measure, lang=(
        S("offences", 35, "traffic offences of a driver that lead to points or to a ban: speeding, drink-driving, driving under the influence of drugs, running a "
          "red light, driving without a licence or without insurance, use of a phone at the wheel, dangerous driving, hit and run"),
        S("bans", 35, "driving bans and measures against the driving licence of one person: driving ban, disqualified from driving, licence suspended, licence "
          "revoked, provisional withdrawal of the licence, obligation to retake the test, medical-psychological assessment ordered, ignition interlock order"),
        S("records", 35, "the state of the driving record of one person as insurers, employers and authorities state it: points on the licence, endorsements, "
          "a clean licence lost, a totting-up ban, a probationary licence withdrawn, an entry in the register of driving offences"),
    ), country=(
        S("points", 20, "the terms of the points system and of the driving bans of this country, with usual values in words that records use (6 penalty points, "
          "3 Punkte in Flensburg, retrait de 4 points, pérdida de 6 puntos, decurtazione di 5 punti, cassação da carta, SR-22, P-plate suspension)", closed=True),
    ), rules="The value is the offence, the ban or the record as a term. A number of points belongs to the value where records write it (6 penalty points); never a "
             "date, a duration, a speed, an amount or a place. Never a parking fine and never a fine as an amount. Carriers state the fact about one driver: 'has "
             "[6 penalty points] on the licence', 'wegen [Trunkenheit am Steuer] angezeigt', 'fait l'objet d'une [suspension de permis]', 'tiene una [retirada "
             "del carné]'."),
    Pool("crime_victim_status", "placed", SONNET, check=_victim, lang=(
        S("violence", 35, "the status of a victim of violence against the person, as police, court, health and social files state it: victim of domestic violence, "
          "victim of assault, survivor of an attempted murder, battered wife, victim of a hate crime, victim of police violence"),
        S("sexual", 35, "the status of a victim of a sexual offence: rape victim, survivor of sexual assault, victim of sexual abuse, victim of sexual exploitation, "
          "victim of incest, victim of sexual harassment"),
        S("abuse_trafficking", 35, "the status of a victim of abuse, trafficking, stalking, threats or coercion: victim of child abuse, victim of human trafficking, "
          "victim of forced marriage, stalking victim, victim of elder abuse, victim of modern slavery, victim of harassment, kidnapping victim"),
    ), rules="The value is the status word with the offence (victim of domestic violence, victime de violences conjugales, Opfer häuslicher Gewalt, víctima de "
             "trata). Only offences against the person: never theft, fraud, a scam, a burglary or damage to property, never an accident, a disaster or an illness. "
             "Give the feminine and the masculine form as two entries where the language has both. Carriers state the status of one person without a date or a "
             "place: 'is a [victim of domestic violence]', 'reconnue [victime de traite des êtres humains]', 'gilt als [Opfer häuslicher Gewalt]'."),
    Pool("protected_witness_or_informant_status", "placed", SONNET, lang=(
        S("witness", 20, "the status of a protected or anonymous witness: protected witness, in witness protection, anonymous witness, witness under special "
          "measures, crown witness, cooperating witness", closed=True),
        S("informant", 20, "the status of a person who informs the police or the justice system: police informant, confidential informant, covert human "
          "intelligence source, collaborator of justice, repentant offender who testifies, whistleblower under protection", closed=True),
        S("programme", 20, "the terms with which a file states that one person is in a protection programme or has a protected identity: witness protection "
          "programme, new identity, relocated under protection, identity withheld by order of the court, protected address", closed=True),
    ), rules="The value is the status as a term. Never the name of an authority or of a real programme of one country, never a plain witness of a case without "
             "protection. Give the feminine and the masculine form as two entries where the language has both. Carriers state the status of one person: 'is a "
             "[protected witness]', 'placé sous le statut de [témoin protégé]', 'ist im [Zeugenschutzprogramm]', 'es [testigo protegido]'."),
    Pool("marital_status", "placed", SONNET, carriers=3, lang=(
        S("values", 45, "the values of a marital-status field: the words, the feminine and masculine forms, the short codes and abbreviations of forms, and the "
          "partnership statuses of each of these countries (PACS, civil partnership, eingetragene Lebenspartnerschaft, união estável, pareja de hecho, de facto, "
          "conjoint de fait, separated)", closed=True),
    ), rules="Carriers use a verb of being or living, or a status word: 'est [divorcée]', 'ist [verwitwet]', 'vive en [unión libre]'. Never a relation noun (wife, ex-mari). No guardianship status."),
    Pool("family_composition", "placed", SONNET, carriers=3, lang=(
        S("values", 25, "the family-composition statuses that forms and benefit files hold: single-parent and large-family statuses, with and without children (single "
          "parent, alleinerziehend, famille monoparentale, parent isolé, familia numerosa, sans enfant)", closed=True),
    ), rules="Status terms only: no count of children, no free phrase about relatives."),
    Pool("legal_capacity_status", "placed", SONNET, country=(
        S("values", 22, "the guardianship and legal-capacity statuses of an adult or a minor in the law of this country, as court and care files state them (sous "
          "curatelle renforcée, unter Betreuung, ward of court, menor tutelado, amministrazione di sostegno, interdito, conservatorship)", closed=True),
    )),
    Pool("occupation_or_job_title", "placed", SONNET, lang=(
        S("trades", 35, "occupations of trades, crafts, construction, industry, transport and agriculture"),
        S("care_education", 35, "occupations of health, care, education and social work"),
        S("office_public", 35, "occupations of office work, administration, finance, law, public service, police and armed forces"),
        S("services", 35, "occupations of retail, hospitality, cleaning, personal services, security, delivery and logistics"),
        S("tech_culture", 35, "occupations of IT, engineering, science, media, arts and sport"),
        S("titles", 35, "job titles with a level or a function, as signatures and CVs write them, also trainee and abbreviated titles (senior nurse, chef de projet, "
          "Sachbearbeiterin, Teamleiter, directora comercial, apprenti, CEO, DRH)"),
    ), rules="Carriers state the job as an attribute of one person: 'works as a [senior nurse]', 'de profession [plombier]', 'ist [Elektriker] von Beruf', 'es "
             "[abogada]'. The article stays outside the brackets."),
    Pool("employment_status", "placed", SONNET, check=_at_work, lang=(
        S("general", 40, "employment statuses of a person in general words (unemployed, retired, self-employed, student, homemaker, job seeker, part-time, on "
          "parental leave, au chômage, Rentnerin, jubilado, disoccupato); no sick leave and no maternity leave"),
    ), country=(
        S("official", 25, "contract types and administrative work statuses of this country (CDI, CDD, intérimaire, Minijob, Kurzarbeit, Elternzeit, autónomo, ERTE, "
          "cassa integrazione, CLT, MEI, zero-hours contract, furloughed, monotributista)", closed=True),
    )),
    Pool("security_clearance_or_military_status", "placed", SONNET, country=(
        S("values", 25, "military, veteran, reserve and conscription statuses of a person in this country (veteran, reservist, Zeitsoldat, Wehrdienst geleistet, "
          "reservista, militare in congedo, conscientious objector, exempté du service national); no security clearance", closed=True),
        S("clearance", 12, "security-clearance and vetting statuses of a person in this country, by the levels that its authorities grant (SC cleared, DV "
          "cleared, Top Secret clearance, habilité secret défense, Ü2-überprüft, nulla osta di sicurezza, habilitación de seguridad); an empty list if this "
          "country grants none", closed=True,
          labels="the security clearance or the vetting level of a person"),
    )),
    Pool("degree_or_qualification", "placed", SONNET, lang=(
        S("levels", 35, "degree levels and qualification words that hold in every one of these countries (bachelor's degree, doctorate, high-school diploma, vocational "
          "certificate, no formal qualifications, licence, Hochschulabschluss)"),
    ), country=(
        S("school_vocational", 35, "school-leaving certificates, school levels and vocational qualifications of this country (bac pro, CAP, Abitur, Mittlere Reife, "
          "Gesellenbrief, GCSEs, A-levels, GED, Bachillerato, maturità, 12.º ano, ensino médio completo, DEC)"),
        S("higher", 35, "higher-education degrees of this country with a field and where usual a grade, as CVs write them (BSc Biology, 2:1; licence de droit; Master 2 "
          "Finance; bac+5; Diplom-Ingenieur; laurea magistrale in Giurisprudenza; licenciatura en Derecho; MBA)"),
    )),
    Pool("school_class_or_year", "placed", HAIKU, country=(
        S("values", 45, "the names of every class or year of the school system of this country, from pre-school to the end of secondary school, as schools write them "
          "(Year 4, CM2, 3. Klasse, 2.º de ESO, terza media, 7th grade)", closed=True),
    ), rules="Carriers state the class of one pupil.", examples={
        "en": "'in [Year 4]', 'a [7th grade] pupil', 'started [Reception] this year'", "fr": "'élève de [CM2]', 'scolarisé en [5e]', 'entre en [seconde]'",
        "es": "'cursa [2.º de ESO]', 'alumna de [3.º de primaria]'", "de": "'besucht die [3. Klasse]', 'geht in die [7. Klasse]'",
        "it": "'frequenta la [terza media]', 'alunno di [seconda elementare]'", "pt": "'frequenta o [5.º ano]', 'aluno do [9.º ano]'"}),
    Pool("benefit_received", "placed", SONNET, country=(
        S("values", 40, "the real social benefits, allowances, pensions and aid schemes that a person receives in this country: the name and the usual abbreviation as "
          "two entries where both are in use (RSA, Bürgergeld, Universal Credit, ingreso mínimo vital, Bolsa Família, SNAP)", closed=True),
    ), rules="Carriers state that one person receives it: 'bénéficiaire du [RSA]', 'bezieht [Bürgergeld]', 'on [Universal Credit]'."),
    Pool("payment_default_status", "placed", SONNET, country=(
        S("values", 25, "payment-default, credit-register, debt-enforcement and personal-insolvency entries of a person in this country, as the status phrase with the "
          "name of the register (fiché FICP, SCHUFA-Eintrag, negativado no Serasa, CCJ, ASNEF, segnalato in CRIF, Privatinsolvenz, Chapter 7 bankruptcy)", closed=True),
    )),
    # ---- organisations ----
    Pool("public_body_name", "plain", HAIKU, check=_no_slots, country=(
        S("justice_police", 50, "real courts, tribunals, prosecution offices and police forces of this country, with their real town or district where the name has one"),
        S("administration", 50, "real ministries, agencies, tax offices, town halls, social-security bodies and job centres of this country, with their real town where "
          "the name has one"),
    )),
    Pool("medical_facility_name", "plain", HAIKU, check=_no_slots, rules=INVENTED + " Never the name of a hospital, clinic or hospital group that exists (no Arrowe "
         "Park Hospital, Sanatorio Otamendi, Charité, Hôpital Necker, Schön Klinik): join the usual head words of this country with an invented name or with a "
         "common saint, plant or landscape name.", country=(
        S("hospitals", 50, "names of hospitals and clinics, in the naming styles of this country"),
        S("practices", 50, "names of group practices, health centres, laboratories and rehabilitation, dialysis and imaging centres, in the naming styles of this country"),
    )),
    Pool("school_or_university_name", "plain", HAIKU, check=_no_slots, country=(
        S("schools", 50, "invented but realistic names of nurseries, primary, secondary and vocational schools, in the naming styles of this country (a school may be "
          "named after a historic figure or a saint)"),
        S("higher", 50, "names of universities and colleges of this country: the real public ones, and invented private ones"),
    )),
    Pool("bank_or_insurer_name", "plain", HAIKU, check=_invented_finance, rules=INVENTED + " A name never holds the name or the brand of a real bank, insurer, health "
         "fund or group, also not with another region (no Crédit Agricole, Caisse d'Épargne, Banque Cantonale, BBVA, Bradesco, Raiffeisen Schweiz). A type word of the "
         "country (Sparkasse, Volksbank, Raiffeisenbank, Banca di Credito Cooperativo, Caja Rural, Credit Union, Mutuelle, Caixa de Crédito) is allowed only with an "
         "invented place or an invented name.", country=(
        S("banks", 50, "names of banks, savings banks, credit unions and building societies, in the naming styles of this country"),
        S("insurers", 50, "names of insurers, health funds, mutual societies and pension funds, in the naming styles of this country"),
    )),
    Pool("association_or_club_name", "plain", HAIKU, check=_no_slots, rules=INVENTED, country=(
        S("sport", 50, "names of sports clubs of many sports, in the naming styles of this country"),
        S("civic", 50, "names of cultural, social, charity, residents', parents', hobby and veterans' associations and of foundations, in the naming styles of this country"),
    )),
    Pool("religious_community_name", "plain", HAIKU, check=_no_slots, rules=INVENTED, country=(
        S("christian", 45, "names of parishes and congregations of the Christian denominations of this country"),
        S("other", 45, "names of communities of the other faiths of this country: mosque associations, Jewish communities, temples, Kingdom Halls, Buddhist centres"),
    )),
    Pool("care_or_custody_facility_name", "plain", HAIKU, check=_no_slots, country=(
        S("care", 45, "invented but realistic names of care homes, nursing homes, shelters, refuges, children's homes and addiction centres, in the naming styles of "
          "this country"),
        S("custody", 45, "names of prisons, remand centres, youth custody centres, immigration detention centres and forensic psychiatric units of this country (the real ones may be named)"),
    )),
    Pool("professional_firm_name", "plain", HAIKU, check=_slots({"{surname}"}), country=(
        S("legal_office", 35, "name patterns of law firms, notary offices, accountancy, tax-adviser and architecture firms of this country, with {surname} where a surname "
          "of a partner stands (Cabinet {surname} & Associés, Kanzlei {surname} & {surname}, Studio Legale {surname})"),
        S("health_shop", 35, "name patterns of pharmacies and of medical, dental, veterinary and physiotherapy practices of this country, with {surname} where a surname "
          "stands, or an invented name without a surname (Farmacia San Roque, Zahnarztpraxis {surname}, Pharmacie du Marché)"),
    ), rules="Write {surname} exactly so; code puts an invented surname there. No given name, no real firm."),
    Pool("wifi_ssid", "plain", HAIKU, check=_ssid, country=(
        S("router_default", 35, "factory-default Wi-Fi network names of the routers that internet providers and shops of this country sell, as patterns: {d} for one "
          "random digit, {h} for one random hexadecimal character in upper case, {a} for one random capital letter (Livebox-{h}{h}{h}{h}, FRITZ!Box 7590 {a}{a}, "
          "Vodafone-{h}{h}{h}{h}{h}{h}, TP-Link_{h}{h}{h}{h})"),
    ), rules="Every pattern holds at least one slot. No name of a person, no public network (eduroam, hotel, café)."),
)
POOL = {pool.type_id: pool for pool in POOLS}

VALUES_SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "string"}}}, "required": ["items"], "additionalProperties": False}
CODES_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object", "properties": {"value": {"type": "string"}, "term": {"type": "string"}}, "required": ["value", "term"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}
PLACED_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "value": {"type": "string"}, "sex": {"type": "string", "enum": list(SEXES)},
            "carriers": {"type": "array", "items": {
                "type": "object", "properties": {"text": {"type": "string"}, "sex": {"type": "string", "enum": list(SEXES)}},
                "required": ["text", "sex"], "additionalProperties": False}}},
        "required": ["value", "sex", "carriers"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}
LABELS_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object", "properties": {"type": {"type": "string"}, "labels": {"type": "array", "items": {"type": "string"}}},
        "required": ["type", "labels"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}
TYPE_LABELS_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "type": {"type": "string"},
            "groups": {"type": "array", "items": {
                "type": "object", "properties": {"countries": {"type": "array", "items": {"type": "string"}}, "labels": {"type": "array", "items": {"type": "string"}}},
                "required": ["countries", "labels"], "additionalProperties": False}}},
        "required": ["type", "groups"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}
SHARED_LABELS_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object", "properties": {"label": {"type": "string"}, "type": {"type": "string"}}, "required": ["label", "type"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}
SCHEMAS = {"placed": PLACED_SCHEMA, "plain": VALUES_SCHEMA, "code": CODES_SCHEMA}


def is_language(scope: str) -> bool:
    return scope in LANGUAGE_NAMES


def language_of(scope: str) -> str:
    return scope if is_language(scope) else LANGUAGE_OF[scope]


def countries_of(type_id: str, language: str) -> tuple[str, ...]:
    """The countries of a language where the entity type exists."""
    allowed = taxonomy.ENTITY[type_id].countries
    return tuple(country for country in taxonomy.LANGUAGE_COUNTRIES[language] if not allowed or country in allowed)


def strata_of(pool: Pool, scope: str) -> tuple[Stratum, ...]:
    if is_language(scope):
        return pool.lang if countries_of(pool.type_id, scope) else ()
    return pool.country if scope in countries_of(pool.type_id, LANGUAGE_OF[scope]) else ()


def asked_count(stratum: Stratum, scope: str) -> int:
    """A country list of an open set is longer when the language has few countries, so that each language has enough entries."""
    if stratum.closed or is_language(scope):
        return stratum.count
    return stratum.count * math.ceil(3 / len(taxonomy.LANGUAGE_COUNTRIES[LANGUAGE_OF[scope]]))


def place_text(scope: str) -> str:
    if is_language(scope):
        names = ", ".join(COUNTRIES[country][2] for country in taxonomy.LANGUAGE_COUNTRIES[scope])
        return f"Language of the entries: {LANGUAGE_NAMES[scope]}. The list serves documents of these countries: {names}. Use only terms that are understood in all of them."
    return f"Country: {COUNTRIES[scope][2]}. Language of the entries: {LANGUAGE_NAMES[LANGUAGE_OF[scope]]}, as written in this country."


def prompt_for(pool: Pool, stratum: Stratum, scope: str) -> str:
    entity_type = taxonomy.ENTITY[pool.type_id]
    label_class = taxonomy.CLASS[entity_type.label_class]
    count = asked_count(stratum, scope)
    amount = f"List all of them (about {count} entries at most). Never invent an entry to reach a number." if stratum.closed else f"List {count} entries."
    parts = [
        place_text(scope),
        f"Entity type: {entity_type.name} (label class {label_class.name}).",
        f"Class definition: {label_class.definition}",
        f"Not in the class: {label_class.boundary}",
        "Examples of the specification, the labelled span in square brackets where it is shorter than the example: " + "; ".join(entity_type.formats),
        f"Stratum to list: {stratum.ask}. {amount}",
    ]
    if pool.kind == "placed":
        parts.append(FIELD_ONLY_RULES if stratum.field_only else PLACED_RULES.replace("{carriers}", str(pool.carriers)).replace("{language}", LANGUAGE_NAMES[language_of(scope)]))
    if pool.kind == "plain":
        parts.append("Each entry is the name exactly as a document writes it.")
    if pool.rules:
        parts.append(pool.rules)
    if pool.examples:
        parts.append(f"Examples of carriers in {LANGUAGE_NAMES[language_of(scope)]}: {pool.examples[language_of(scope)]}.")
    return "\n".join(parts)


def label_id(type_id: str, stratum: Stratum) -> str:
    """The key of the field labels of an entry: the entity type, or the type and the stratum when the stratum has labels of its own. "" for phrases only."""
    if stratum.phrase_only:
        return ""
    return f"{type_id}/{stratum.key}" if stratum.labels else type_id


def label_subjects(language: str) -> dict[str, str]:
    """Label id -> what the field holds, for every placed entity type of the language and every stratum with labels of its own."""
    subjects = {}
    for pool in POOLS:
        if pool.kind != "placed" or not countries_of(pool.type_id, language):
            continue
        entity_type = taxonomy.ENTITY[pool.type_id]
        subjects[pool.type_id] = f"{entity_type.name}{LABEL_NOTES.get(pool.type_id, '')}. Cue words of the specification: {'; '.join(entity_type.cues)}"
        subjects.update({label_id(pool.type_id, stratum): stratum.labels for stratum in pool.lang + pool.country if stratum.labels})
    return subjects


def labels_prompt(language: str, subjects: dict[str, str]) -> str:
    names = ", ".join(COUNTRIES[country][2] for country in taxonomy.LANGUAGE_COUNTRIES[language])
    return (
        f"Language: {LANGUAGE_NAMES[language]} ({names}).\nFor each attribute of a person below, list the 3 or 4 most usual field labels that real forms, "
        "registers, HR, school and medical systems and data exports in this language use for a field whose value is this attribute. The value of the field is a "
        "word or a term (for a marital status 'married', for a diagnosis 'asthma', for a vaccination 'MMR'), and the label fits EVERY such value: it is generic. "
        "Wrong labels: the name of one value or of one register ('Shop steward', 'County court judgment', 'Addiction', 'RQTH'); a yes/no field ('Pregnant', "
        "'Booster', 'Vaccins à jour'); a field that holds a date, a number, a rate, a dose or a name ('Dependants', 'Date du dernier vaccin', 'Taux "
        "d'incapacité'); a phrase that needs a continuation ('Suivi en', 'Member of party', 'Died of', 'Referred to'); a label with answer options ('M/F', "
        "'Employed/Unemployed'); the label of another attribute (a title field 'Anrede' or 'Civilité' for the sex; 'Function' for a union fee). Test every "
        "label with three different values of the attribute in the pattern 'label: value' (Geschlecht: divers is right; Anrede: divers, Suchterkrankung: "
        "Depression and Bezieht: Kindergeld are wrong) and keep only the labels that read right with all three. Every label is in the language named above. "
        "Give the label text only: no colon, no brackets. Include a short or abbreviated label where real forms use one. Copy the attribute id into \"type\".\n"
        + "\n".join(f"- {key}: {subject}" for key, subject in subjects.items())
    )


def labelled_types(language: str) -> dict[str, tuple[str, ...]]:
    """Entity type id -> the countries of the language where the type exists, for every entity type with a sheet or pool value (also the planned ones)."""
    found = {entity_type.id: countries_of(entity_type.id, language) for entity_type in taxonomy.ENTITY_TYPES if entity_type.source != "annotator"}
    return {type_id: countries for type_id, countries in found.items() if countries}


def type_subject(type_id: str, language: str, countries: tuple[str, ...], checked: TypeLabels) -> str:
    """The line of one entity type in the prompt of the type labels: its taxonomy entry, and what earlier answers gave."""
    entity_type = taxonomy.ENTITY[type_id]
    elsewhere = [country for country in taxonomy.COUNTRY_KEYS if country not in taxonomy.LANGUAGE_COUNTRIES[language]]
    formats = [form for form in entity_type.formats if not any(taxonomy.format_names_country(form, country) for country in elsewhere)
               or any(taxonomy.format_names_country(form, country) for country in countries)]
    kept = dict.fromkeys(label for labels in checked.labels[type_id].values() for label in labels)
    parts = [f"- {type_id} [{', '.join(countries)}]: {entity_type.name}{LABEL_NOTES.get(type_id, '')}. Class {entity_type.label_class}."]
    if entity_type.cues:
        parts.append(f"Cue words of the specification: {'; '.join(entity_type.cues)}.")
    parts.append(f"Formats, each with an example value: {'; '.join(formats[:MAX_FORMATS_IN_PROMPT])}.")
    if kept:
        parts.append(f"It has these labels already, give other ones: {'; '.join(kept)}.")
    unnamed = dict.fromkeys(kind for labels in checked.labels[type_id].values() for kind in unnamed_kinds(type_id, labels))
    if unnamed:
        parts.append(f"No written label names these numbers yet, so give two or more labels for each of them first: {'; '.join(unnamed)}.")
    if checked.rejected[type_id]:
        parts.append("Never give these again (wrong language, a value in the label, or the label of a type of another class): "
                     f"{'; '.join(checked.rejected[type_id])}.")
    return " ".join(parts)


def type_labels_prompt(language: str, type_ids: list[str], checked: TypeLabels) -> str:
    """The prompt for the field labels of some entity types of one language. checked: what the answers so far gave."""
    types = labelled_types(language)
    names = ", ".join(f"{country} = {COUNTRIES[country][2]}" for country in taxonomy.LANGUAGE_COUNTRIES[language])
    return (
        f"Language: {LANGUAGE_NAMES[language]}. Countries: {names}.\nFor each entity type below, list the field labels that real paper and web forms, "
        "registers, business systems and data exports of these countries print for a field that holds one value of this type: 6 to 10 labels per type, the "
        "most usual first. Give the kinds of label that real documents show: the full label of a form ('Date de naissance', 'Numéro de sécurité sociale'); "
        "the usual short forms and abbreviations ('Né(e) le', 'N° SS', 'Tél.'); and one or two names that a database export, a CSV header or a JSON key uses "
        "('NIR', 'date_naissance', 'num_secu').\nRules:\n"
        "- A national number or document has the names that its own country gives it ('NIR' and 'N° de sécurité sociale' for the French number, 'Steuer-ID' "
        "and 'IdNr.' for the German one). Never translate an English label for it, and never use the name of the like number of another country.\n"
        "- The countries where the type exists stand in square brackets after its id. When all of them write the labels alike, give one group with all these "
        "countries. When they differ (another word, another spelling, another name of the office or of the document: US 'ZIP code', GB 'Postcode'; PT "
        "'Telemóvel', BR 'Celular'), give one group per country or set of countries. Every country in the brackets stands in exactly one group.\n"
        f"- Every label is {LANGUAGE_NAMES[language]} as these countries write it. A name that their systems keep in English or as a code stays as it is "
        "(IBAN, BIC, PIN, API key, access_token, hostname), and a key of a data export may be English where their systems use English keys (first_name, "
        "iban); the key of a national number has its national name (num_secu, steuer_id). The examples of this prompt and the cue words of the "
        f"specification are in several languages: use only the {LANGUAGE_NAMES[language]} ones. A country with several languages has a name of the number "
        f"in each of them: give only the {LANGUAGE_NAMES[language]} name ('N° AVS' in French, never 'AHV-Nr.'; 'SIN' in English, never 'NAS').\n"
        "- A label names its type and no other: a reader who sees only the label knows what the field holds. Never give a label that fits the values of "
        "another type of this list as well ('Number', 'Code', 'ID', 'Reference', 'Date' alone; 'Account number' for a customer number; 'Card number' for a "
        "health card; 'Nationality' for a country). Two types of the same class may share a label.\n"
        "- Code picks the format of the value and then one label of the type, so a label is right for EVERY value and every format of the type. Where a "
        "type covers two numbers or two things, give the labels that name both ('Height and weight', 'ABI/CAB', 'POD/PDR', 'Issued or expires'); give the "
        "label of one of them ('Height', 'CAB', 'Date of issue') only when the language has no label for both.\n"
        f"- A label is the name of a field. It holds no value, no example, no answer options, no unit, no instruction and no colon; it is no title of a "
        f"person, no greeting, no sentence and no phrase of a letter ('Write to', 'Email us'). At most {MAX_LABEL_LENGTH} characters. No duplicates inside "
        "a group.\n"
        "Copy the type id into \"type\" and the country codes into \"countries\".\nEntity types:\n"
        + "\n".join(type_subject(type_id, language, types[type_id], checked) for type_id in type_ids)
    )


def shared_labels_prompt(language: str, shared: dict[str, list[str]]) -> str:
    """The prompt for the judge of the labels that entity types of two or more classes have. shared: label -> the entity types that have it."""
    names = ", ".join(COUNTRIES[country][2] for country in taxonomy.LANGUAGE_COUNTRIES[language])
    lines = (f"- {label}: " + "; ".join(f"{type_id} ({taxonomy.ENTITY[type_id].name}, class {taxonomy.ENTITY[type_id].label_class})" for type_id in type_ids)
             for label, type_ids in shared.items())
    return (
        f"Language: {LANGUAGE_NAMES[language]} ({names}).\nEach field label below was proposed for entity types of two or more classes. For each label, decide "
        "what the field holds when a reader of a form, a table header or a data export of these countries sees this label and nothing else. Give in \"type\" "
        "the id of the one listed entity type that the label names. Give \"\" when no single answer is right: the label is in real use for the values of two "
        "or more of the listed types of different classes ('Account number' for a bank account and for a customer account), or it names none of them well. "
        "A type whose value stands inside another value (the name of a person inside a host name or a file name) does not make a label ambiguous: the "
        "label names the outer value ('Hostname' names the host name). "
        "Copy the label into \"label\".\n" + "\n".join(lines)
    )


def ask(client: anthropic.Anthropic, model: str, prompt: str, schema: dict, usage: Counter) -> list:
    """One structured call. The client retries rate limits and overload errors by itself."""
    if model not in ALLOWED_MODELS:
        raise ValueError(f"model {model} is not allowed in this project")
    for _ in range(ATTEMPTS):
        response = client.messages.create(
            model=model, max_tokens=MAX_TOKENS, system=SYSTEM, messages=[{"role": "user", "content": prompt}],
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        )
        usage["input_tokens"] += response.usage.input_tokens
        usage["output_tokens"] += response.usage.output_tokens
        usage["calls"] += 1
        if response.stop_reason == "end_turn":
            return json.loads(next(block.text for block in response.content if block.type == "text"))["items"]
    raise RuntimeError(f"no complete answer after {ATTEMPTS} attempts (last stop_reason {response.stop_reason}) for prompt: {prompt[:120]}")


def starts_with_article(text: str, language: str) -> bool:
    word = FIRST_WORD.match(text)
    return word is not None and word.group() in ARTICLES[language] and (word.group().endswith("'") or text[word.end():word.end() + 1] == " ")


@functools.cache
def person_names(language: str) -> frozenset[str]:
    """The one-word given names and surnames of the country pools of a language. PERSON_NAME is a closed class: a carrier must not hold a name."""
    names: set[str] = set()
    for country in taxonomy.LANGUAGE_COUNTRIES[language]:
        pools = json.loads((COUNTRY_POOLS / f"{country}.json").read_text())["pools"]
        names.update(name for key in ("given_female", "given_male", "surname") for name in pools[key] if " " not in name)
    return frozenset(names)


def value_fault(value: str, language: str, names: bool = False) -> str:
    """The reason why a value cannot be a labelled span, or ""."""
    if not value or len(value) > MAX_VALUE_LENGTH or "\n" in value or "[" in value or "]" in value:
        return "shape"
    if not value[0].isalnum() and value[0] not in "'’(«+#§":
        return "starts_with_punctuation"
    if value[-1] in ".,;:" and not re.search(r"[^\W\d_]\.$", value):
        return "ends_with_punctuation"
    return "article" if not names and starts_with_article(value, language) else ""


def carrier_fault(text: str, sex: str, entry: dict, language: str, names: bool = False) -> str:
    """The reason why a carrier phrase is dropped, or ""."""
    if text.count("[") != 1 or text.count("]") != 1 or text.index("[") > text.index("]") or len(text) > MAX_CARRIER_LENGTH or "\n" in text:
        return "brackets"
    span = text[text.index("[") + 1:text.index("]")]
    plain = text.replace("[", "").replace("]", "")
    outside = text[:text.index("[")] + text[text.index("]") + 1:]
    if span != span.strip() or value_fault(span, language, names):
        return "span_boundary"
    if language in REVIEWED_OUT_CARRIERS and REVIEWED_OUT_CARRIERS[language].search(text):
        return "reviewed_out"
    if not re.search(r"[^\W\d_]", outside):
        return "no_cue"
    if plain.count(span) != 1:
        return "value_twice"
    similarity = difflib.SequenceMatcher(None, span.casefold(), entry["value"].casefold()).ratio()
    if similarity < (1 if names else MIN_SPAN_SIMILARITY):  # a name is not inflected
        return "span_is_not_the_value"
    if re.search(r"\d", outside):
        return "other_data"
    if any(word[0].isupper() and word in person_names(language) for word in WORD.findall(outside)):
        return "person_name"
    return "sex_mismatch" if entry["sex"] != "any" and sex not in (entry["sex"], "any") else ""


def agreement(text: str, language: str) -> tuple[str, str | None] | None:
    """The sex that the words outside the brackets of a carrier show, and the same carrier for a female person when code can write it.

    None when no word shows a sex. English: a pronoun of the third person. The other languages: an AGREEING word at the head of the carrier.
    """
    outside = text[:text.index("[")] + text[text.index("]") + 1:]
    if language == "en":
        shown = [sex for sex, pronoun in ENGLISH_PRONOUNS.items() if pronoun.search(outside)]
        return (shown[0], None) if len(shown) == 1 else None
    flags = 0 if language == "de" else re.IGNORECASE  # German nouns have a capital
    for masculine, feminine in AGREEING[language].items():
        after = AFTER_AGREEING[language].get(masculine, r"\b")
        match = re.match(rf"({BEFORE_AGREEING[language]})({re.escape(masculine)})(?={after})", text, flags)
        if match is None:
            continue
        if re.search(rf"\b{re.escape(feminine)}\b", outside, flags):
            return None  # both forms: "nommé ou nommée [commissaire]"
        rest = text[match.end():]
        others = any(re.search(rf"\b{re.escape(other)}\b", rest[:rest.index("[")] + rest[rest.index("]") + 1:], flags) for other in AGREEING[language])
        before = match.group(1).replace(*AUXILIARY_FEMININE.get(language, ("", "")))
        feminine = feminine.capitalize() if match.group(2)[0].isupper() else feminine
        return "M", None if others else before + feminine + rest
    return None


def with_agreement(entry: dict, language: str, names: bool, fixed: Counter) -> list[dict]:
    """The carriers of an entry with the sex that their grammar shows.

    A carrier whose grammar shows a sex gets that sex, whatever sex the model gave it (the models gave "any" to masculine forms, and F to a
    masculine form about a fact of women), or is left out when the entry fits only the other sex. A masculine carrier gets its feminine twin
    when the entry fits women.
    """
    carriers, texts = [], {carrier["text"] for carrier in entry["carriers"]}
    for carrier in entry["carriers"]:
        shown = agreement(carrier["text"], language)
        if shown is None:
            carriers.append(carrier)
            continue
        sex, twin = shown
        if entry["sex"] in ("any", sex):
            carriers.append({"text": carrier["text"], "sex": sex})
            fixed["sex_set"] += carrier["sex"] != sex
        else:
            fixed["wrong_sex_left_out"] += 1
        if twin is not None and entry["sex"] != "M" and twin not in texts and not carrier_fault(twin, "F", entry, language, names):
            carriers.append({"text": twin, "sex": "F"})
            texts.add(twin)
            fixed["twin_added"] += 1
    return carriers


def piece_fault(pool: Pool, piece: str, language: str) -> str:
    """"outside_word" when the labelled piece of a placed list of an annotated class starts with a word that stands outside the span (a verb, an
    answer word, the negation word of a denied fact: makers/pooled.py outside_word), or is such a word alone as a text writes it ("smokes",
    "fuma"; the code "USA" is not the verb "usa"), else "". The annotator pass labels the term alone, and a sheet piece with other ends gives
    the same class two ways to end a span."""
    annotated = pool.kind == "placed" and taxonomy.CLASS[taxonomy.ENTITY[pool.type_id].label_class].completion == "annotated"
    return "outside_word" if annotated and (outside_word(piece, language) or piece in OUTSIDE_FIRST_WORDS[language]) else ""


def span_fault(pool: Pool, text: str, language: str) -> str:
    """piece_fault of the span of a carrier that carrier_fault accepted."""
    return piece_fault(pool, text[text.index("[") + 1:text.index("]")], language)


def reviewed_out(scope: str, list_id: str, value: str) -> bool:
    return value in REVIEWED_OUT.get((scope, list_id), ())


def clean_placed(pool: Pool, stratum: Stratum, items: list[dict], scope: str, dropped: Counter, fixed: Counter) -> list[dict]:
    language, entries = language_of(scope), []
    for item in items:
        entry = {"value": item["value"].strip(), "sex": stratum.sex or item["sex"], "stratum": stratum.key, "format": stratum.format,
                 "labels": label_id(pool.type_id, stratum), "carriers": []}
        fault = (value_fault(entry["value"], language, pool.names) or list_fault(pool, entry["value"], stratum.key, scope)
                 or piece_fault(pool, entry["value"], language))
        if not fault and reviewed_out(scope, pool.type_id, entry["value"]):
            fault = "reviewed_out"
        if fault:
            dropped[f"entry:{fault}"] += 1
            continue
        for carrier in item["carriers"]:
            text = carrier["text"].strip()
            fault = "field_only" if stratum.field_only else carrier_fault(text, carrier["sex"], entry, language, pool.names) or span_fault(pool, text, language)
            if fault:
                dropped[f"carrier:{fault}"] += 1
            elif text not in [kept["text"] for kept in entry["carriers"]]:
                entry["carriers"].append({"text": text, "sex": carrier["sex"]})
        entry["carriers"] = with_agreement(entry, language, pool.names, fixed)
        if not entry["carriers"] and not stratum.field_only:
            dropped["entry:no_carrier"] += 1
            continue
        entries.append(entry)
    return entries


def clean_values(pool: Pool, stratum: Stratum, items: list, scope: str, dropped: Counter) -> list[dict]:
    """Entries of a plain list (strings) or of a code list (value and term)."""
    language, entries = language_of(scope), []
    for item in items:
        entry = {"value": item.strip(), "stratum": stratum.key, "format": stratum.format} if isinstance(item, str) else \
                {"value": item["value"].strip(), "term": item["term"].strip(), "stratum": stratum.key, "format": stratum.format}
        fault = value_fault(SLOT.sub("x", entry["value"]), language) or list_fault(pool, entry["value"], stratum.key, scope)
        if not fault and pool.kind == "plain" and len(SLOT.sub("x", entry["value"])) < taxonomy.MIN_FREE_MATCH_LENGTH:
            fault = "too_short"
        if not fault and reviewed_out(scope, pool.type_id, entry["value"]):
            fault = "reviewed_out"
        if fault:
            dropped[f"entry:{fault}"] += 1
        else:
            entries.append(entry)
    return entries


def without_repeats(entries: list[dict], dropped: Counter) -> list[dict]:
    """Keep the first entry of each value (and sex)."""
    seen, kept = set(), []
    for entry in entries:
        key = (entry["value"].casefold(), entry.get("sex"))
        if key in seen:
            dropped["entry:repeat"] += 1
        else:
            seen.add(key)
            kept.append(entry)
    return kept


def build_list(client: anthropic.Anthropic, pool: Pool, scope: str, date: str, existing: dict | None) -> dict:
    """Ask the strata of one entity type and scope that the existing list does not hold, check the answers and return the record of the list.

    The date of the record is the date of its last stratum.
    """
    usage, dropped, fixed, prompts, entries = Counter(), Counter(), Counter(), [], []
    if existing is not None:
        prompts, entries = list(existing["prompts"]), list(existing["entries"])
        usage.update(existing["usage"])
        dropped.update(existing["counts"]["dropped"])
        fixed.update(existing["counts"]["fixed"])
    for stratum in strata_of(pool, scope):
        if stratum.key in {asked["stratum"] for asked in prompts}:
            continue
        prompt = prompt_for(pool, stratum, scope)
        items = ask(client, pool.model, prompt, SCHEMAS[pool.kind], usage)
        kept = clean_placed(pool, stratum, items, scope, dropped, fixed) if pool.kind == "placed" else clean_values(pool, stratum, items, scope, dropped)
        prompts.append({"stratum": stratum.key, "prompt": prompt, "asked": asked_count(stratum, scope), "returned": len(items), "kept": len(kept)})
        entries += kept
    entries = without_repeats(entries, dropped)
    return {"kind": pool.kind, "model": pool.model, "date": date, "system": SYSTEM, "prompts": prompts, "counts": counts_of(entries, dropped, fixed),
            "usage": dict(usage), "entries": entries}


def counts_of(entries: list[dict], dropped: Counter, fixed: Counter) -> dict:
    """The counts of a list record: what it holds, what the checks dropped and what code corrected (sex of entries and carriers, feminine twins)."""
    return {"entries": len(entries), "carriers": sum(len(entry.get("carriers", ())) for entry in entries), "dropped": dict(sorted(dropped.items())),
            "fixed": dict(sorted(fixed.items()))}


def label_reviewed_out(language: str, label_key: str, label: str) -> bool:
    """True if a reader took the label out of the labels of this label id or entity type (REVIEWED_OUT_LABELS), in any case of its letters."""
    return label.casefold() in {reviewed.casefold() for reviewed in REVIEWED_OUT_LABELS.get(language, {}).get(label_key, ())}


def kept_labels(language: str, label_key: str, labels: list[str], dropped: Counter) -> list[str]:
    """The field labels of one label id that pass the checks, each once."""
    cleaned = [label.strip().rstrip(":").strip() for label in labels]
    kept = list(dict.fromkeys(
        label for label in cleaned if label and len(label) <= MAX_LABEL_LENGTH and not re.search(r"[\[\](){}:\n]", label)
        and not label_reviewed_out(language, label_key, label)
    ))
    dropped["label"] += len(cleaned) - len(kept)
    return kept


def placed_labels(client: anthropic.Anthropic, language: str, subjects: dict[str, str], usage: Counter) -> tuple[str, dict[str, list[str]], Counter]:
    """Ask the field labels of these label ids of one language: the prompt, the labels that pass the checks, the count of dropped labels."""
    prompt, dropped = labels_prompt(language, subjects), Counter()
    answer = {item["type"]: item["labels"] for item in ask(client, SONNET, prompt, LABELS_SCHEMA, usage)}
    labels = {label_key: kept_labels(language, label_key, answer.get(label_key, []), dropped) for label_key in subjects}
    short = [label_key for label_key, kept in labels.items() if len(kept) < MIN_LABELS]
    if short:
        raise RuntimeError(f"{language}: fewer than {MIN_LABELS} field labels for {', '.join(short)}")
    return prompt, labels, dropped


def wrong_language(label: str, type_id: str, language: str) -> bool:
    """True if a label is not of the language: an English label with a letter outside ASCII, a label of another language with a word that only English
    has. English stays where systems of every country write it: the types of TECHNICAL_GROUPS, and a key of a data export (first_name) of a type that
    is not of one country (the key of a national number has its national name)."""
    entity_type = taxonomy.ENTITY[type_id]
    if language == "en":
        return not label.isascii()
    if taxonomy.CLASS[entity_type.label_class].group in TECHNICAL_GROUPS or (not entity_type.countries and EXPORT_KEY.fullmatch(label)):
        return False
    return not (ENGLISH_ONLY - {"name"} if language == "de" else ENGLISH_ONLY).isdisjoint(re.findall(r"[^\W\d_]+", label.lower()))


def type_label_fault(label: str, type_id: str, language: str, country: str) -> str:
    """The reason why a field label of an entity type is dropped for a country, or ""."""
    if not label or len(label) > MAX_LABEL_LENGTH or re.search(r"[\[\]{}:=\n]", label):
        return "shape"
    examples = (re.sub(r".*\[(.*)\].*", r"\1", form.rsplit(": ", 1)[1]) for form in taxonomy.ENTITY[type_id].formats)
    if LABEL_HOLDS_VALUE.search(label) or any(len(example) >= taxonomy.MIN_FREE_MATCH_LENGTH and example in label for example in examples):
        return "value"
    if PATH_OR_FILE_NAME.fullmatch(label):
        return "path_or_file_name"
    if label_reviewed_out(language, type_id, label):
        return "reviewed_out"
    if type_id == "place_of_birth" and not wide_kind_model.birth_word(label):
        return "no_birth_cue"  # decision S06: a place is PLACE_OF_BIRTH only with a birth cue, which is the label on a form ("Lieu d'origine" is none)
    if wrong_language(label, type_id, language):
        return "language"
    foreign = FOREIGN_SPELLING.get(country)  # written for running text: a label starts its words with capital letters
    return "spelling" if foreign and (foreign.search(label) or foreign.search(label.lower())) else ""


@dataclass
class TypeLabels:
    """What the checks make of the reviewed labels of the placed entries and of the answers of the type-label calls of one language."""

    labels: dict[str, dict[str, list[str]]]  # entity type id -> country -> the labels within the limit (within_the_limit)
    dropped: Counter  # dropped labels by reason
    rejected: dict[str, list[str]]  # entity type id -> the labels it lost
    unjudged: dict[str, list[str]]  # a label of two or more classes that the judge has not seen -> the entity types that have it


def answers_of(prompts: list[dict], stratum: str) -> list[dict]:
    """The saved answers of the calls of one kind (TYPE_LABELS or SHARED_LABELS) of a record, in the order of the calls."""
    return [item for asked in prompts if asked["stratum"] == stratum for item in asked["answer"]]


def offered_labels(language: str, prompts: list[dict], placed: dict[str, list[str]]) -> list[tuple[str, str, str]]:
    """Every label that the reviewed labels of the placed entries and the saved answers give: (entity type id, country, label)."""
    types = labelled_types(language)
    reviewed = [(type_id, country, label) for type_id, labels in placed.items() if type_id in types for country in types[type_id] for label in labels]
    return reviewed + [(item["type"], country, label) for item in answers_of(prompts, TYPE_LABELS) for group in item["groups"]
                       for country in group["countries"] for label in group["labels"]]


def checked_type_labels(language: str, prompts: list[dict], placed: dict[str, list[str]]) -> TypeLabels:
    """The field labels of every entity type of a language. An entity type with reviewed labels (placed: the labels of its placed entries) has these;
    every other one has the labels of the saved answers.

    A label must pass type_label_fault(). A label that types of two or more classes have in the language does not show the class, so one class owns it:
    the class of the placed entries that have it as their label, else the class that the judge gave it. The types of the other classes lose it. A
    label without one owner (the placed entries of two classes have it, the judge named no type, or the judge has not seen it) stays only with the
    entity types whose evidence is "shape": there the value shows the class.
    """
    types, dropped = labelled_types(language), Counter()
    passed: dict[tuple[str, str], list[str]] = {(type_id, country): [] for type_id, countries in types.items() for country in countries}
    rejected: dict[str, list[str]] = {type_id: [] for type_id in types}
    for type_id, country, label in offered_labels(language, prompts, placed):
        if (type_id, country) not in passed:
            dropped["not_asked"] += 1
            continue
        label = label.strip().rstrip(":").strip()
        label = label.replace("ß", "ss") if country in NO_ESZETT else label
        fault = type_label_fault(label, type_id, language, country)
        if fault:
            dropped[fault] += 1
            rejected[type_id].append(label)
        elif label not in passed[type_id, country]:
            passed[type_id, country].append(label)
    reviewed: dict[str, set[str]] = {}  # label in lower case -> the classes of the placed entries that have it
    for label_key, labels in placed.items():
        for label in labels:
            reviewed.setdefault(label.casefold(), set()).add(taxonomy.ENTITY[label_key.split("/")[0]].label_class)
    holders: dict[str, dict[str, None]] = {}  # label in lower case -> the entity types that have it
    for (type_id, _), labels in passed.items():
        for label in labels:
            holders.setdefault(label.casefold(), {})[type_id] = None
    judged = {verdict["label"].casefold(): taxonomy.ENTITY[verdict["type"]].label_class if verdict["type"] in taxonomy.ENTITY else ""
              for verdict in answers_of(prompts, SHARED_LABELS)}
    owner, unjudged = {}, {}  # label in lower case -> the one class that keeps it, "" for none; a label with no entry belongs to one class
    for label, type_ids in holders.items():
        classes = {taxonomy.ENTITY[type_id].label_class for type_id in type_ids} | reviewed.get(label, set())
        if len(classes) == 1:
            continue
        if label in reviewed:
            owner[label] = next(iter(reviewed[label])) if len(reviewed[label]) == 1 else ""
        elif label in judged:
            owner[label] = judged[label] if judged[label] in classes else ""
        else:
            owner[label], unjudged[label] = "", list(type_ids)
    found: dict[str, dict[str, list[str]]] = {type_id: {} for type_id in types}
    for (type_id, country), labels in passed.items():
        entity_type, kept = taxonomy.ENTITY[type_id], []
        for label in labels:
            keeper = owner.get(label.casefold(), entity_type.label_class)
            if keeper == entity_type.label_class or (not keeper and entity_type.evidence == "shape"):
                kept.append(label)
            else:
                dropped["other_class" if keeper else "shared"] += 1
                rejected[type_id].append(label)
        found[type_id][country] = within_the_limit(type_id, kept)
    return TypeLabels(found, dropped, {type_id: list(dict.fromkeys(labels)) for type_id, labels in rejected.items()}, unjudged)


def unnamed_kinds(type_id: str, labels: Iterable[str]) -> list[str]:
    """The kinds of number of an entity type that no written label of the list names. The maker of a type with several kinds of number puts
    a number only under a label that names its kind (makers/government.py NAMED_KINDS), so such a kind is never made under a written label
    in a country with these labels. A key of a data export is no written label. [] for every other entity type."""
    if type_id not in government.NAMED_KINDS:
        return []
    written = [label for label in labels if not KEY_LABEL.fullmatch(label)]
    return [kind for kind in government.NUMBER_LABELS[type_id] if kind != "-" and not government._of_kind(type_id, kind, written)]


def within_the_limit(type_id: str, labels: list[str]) -> list[str]:
    """The first MAX_TYPE_LABELS labels of an entity type in a country and, for a kind of number that none of them names, the first later
    label that names it: the answer to a second ask stands after the labels of the first, and the limit must not cut the label that the
    ask was for (measured at gate G3: nine English labels of a lab number, none of a report number)."""
    kept, later = labels[:MAX_TYPE_LABELS], labels[MAX_TYPE_LABELS:]
    written = [label for label in later if not KEY_LABEL.fullmatch(label)]
    return kept + [named[0] for kind in unnamed_kinds(type_id, kept) if (named := government._of_kind(type_id, kind, written))]


def short_types(language: str, labels: dict[str, dict[str, list[str]]]) -> list[str]:
    """The entity types to ask: those with fewer than MIN_TYPE_LABELS field labels in a country of the language (with reviewed labels: with none),
    and those with a kind of number that no written label of a country names (unnamed_kinds). Types of one class group stand together."""
    reviewed = label_subjects(language)

    def is_short(type_id: str, country: str) -> bool:
        found = labels.get(type_id, {}).get(country, ())
        return len(found) < (1 if type_id in reviewed else MIN_TYPE_LABELS) or bool(unnamed_kinds(type_id, found))

    short = [type_id for type_id, countries in labelled_types(language).items() if any(is_short(type_id, country) for country in countries)]
    return sorted(short, key=lambda type_id: taxonomy.GROUPS.index(taxonomy.CLASS[taxonomy.ENTITY[type_id].label_class].group))


def with_type_labels(record: dict, language: str, prompts: list[dict]) -> dict:
    """The record of the field labels with the type labels that the answers of these prompts give."""
    checked = checked_type_labels(language, prompts, record["labels"])
    counts = {**record["counts"], TYPE_LABELS: sum(len(found) for by_country in checked.labels.values() for found in by_country.values()),
              "type_labels_dropped": dict(sorted(checked.dropped.items()))}
    return {**record, "prompts": prompts, "counts": counts, TYPE_LABELS: checked.labels}


def ask_all(client: anthropic.Anthropic, asked: list[str], schema: dict, stratum: str, usage: Counter) -> list[dict]:
    """Several calls at once: the prompt records with their answers. Adds the tokens to usage."""
    usages = [Counter() for _ in asked]
    with ThreadPoolExecutor(CALLS_AT_ONCE) as executor:
        answers = list(executor.map(lambda prompt, used: ask(client, SONNET, prompt, schema, used), asked, usages))
    usage.update(sum(usages, Counter()))
    return [{"stratum": stratum, "prompt": prompt, "answer": answer} for prompt, answer in zip(asked, answers, strict=True)]


def judge_shared(client: anthropic.Anthropic, language: str, prompts: list[dict], placed: dict[str, list[str]], usage: Counter) -> list[dict]:
    """The prompts with the verdicts of the judge on every label of two or more classes that it has not seen."""
    unjudged = list(checked_type_labels(language, prompts, placed).unjudged.items())
    asked = [shared_labels_prompt(language, dict(unjudged[start:start + SHARED_PER_CALL])) for start in range(0, len(unjudged), SHARED_PER_CALL)]
    return prompts + ask_all(client, asked, SHARED_LABELS_SCHEMA, SHARED_LABELS, usage)


def build_labels(client: anthropic.Anthropic, language: str, date: str, existing: dict | None) -> dict:
    """The record "field_labels" of a language: the labels of the placed entries (the label ids that the record lacks are asked) and the labels of every
    entity type.

    The type labels are asked in rounds: a round asks the entity types that have fewer than MIN_TYPE_LABELS labels after the checks, with the labels they
    have and the labels that were dropped. The record may still hold short types after TYPE_LABEL_ROUNDS rounds: is_complete() tells.
    """
    record = existing or {"kind": "labels", "model": SONNET, "date": date, "system": SYSTEM, "prompts": [], "counts": {}, "usage": {}, "labels": {}}
    prompts, usage = list(record["prompts"]), Counter(record["usage"])
    missing = {label_key: subject for label_key, subject in label_subjects(language).items() if label_key not in record["labels"]}
    if missing:
        prompt, asked_labels, dropped = placed_labels(client, language, missing, usage)
        prompts.append({"stratum": "labels", "prompt": prompt})
        labels = {**record["labels"], **asked_labels}
        counts = {**record["counts"], "labels": sum(len(kept) for kept in labels.values()), "dropped": dict(Counter(record["counts"].get("dropped", {})) + dropped)}
        record = {**record, "date": date, "labels": labels, "counts": counts}
    for _ in range(TYPE_LABEL_ROUNDS):
        prompts = judge_shared(client, language, prompts, record["labels"], usage)
        checked = checked_type_labels(language, prompts, record["labels"])
        short = short_types(language, checked.labels)
        if not short:
            break
        asked = [type_labels_prompt(language, short[start:start + TYPES_PER_CALL], checked) for start in range(0, len(short), TYPES_PER_CALL)]
        prompts += ask_all(client, asked, TYPE_LABELS_SCHEMA, TYPE_LABELS, usage)
        record = {**record, "date": date}
    prompts = judge_shared(client, language, prompts, record["labels"], usage)  # the last round may have brought new labels of two classes
    return with_type_labels({**record, "usage": dict(usage)}, language, prompts)


# ---- place links: where each place of the place pool lies ----

REGIONS, PLACES = "regions", "places"  # the strata of the calls of a place-links record
PLACES_PER_CALL = 60
MAX_QUARTERS = 4
MAX_PLACE_NAME_LENGTH = 60
# The level between the town and the region, with examples of its form, where the list of district_or_county shows another level. None: documents
# of the country write no such level (the municipality has the name of the town).
# BE: 3 of the 10 arrondissements that a reader checked on 2026-11-25 were those of before the reform of 2019, so the level is not used.
# PT: the distrito is the first level of the state (the list of region_or_state holds it, class REGION_OR_COUNTRY): it is no county.
COUNTY_LEVELS = {"AU": ("the local government area", ("City of Parramatta", "Shire of Yarra Ranges", "City of Greater Geelong")), "BE": None, "BR": None,
                 "CO": None, "PT": None}
# country -> the form of a county that can stand under the field labels of its level (makers/pooled.py DISTRICT_LABELS). A unit of another kind
# (a parish under "County", a concelho under "Distrito", a metropolitan city under "Provincia") is left out.
COUNTY_FORMS = {
    "US": re.compile(r".+ County"), "CH_FR": re.compile(r"district d.+"), "QC": re.compile(r"MRC .+"), "IT": re.compile(r"provincia d.+"),
    "GB": re.compile(r".+shire|County \w+|Rutland|Powys|Gwent|Gwynedd|Ceredigion|Highland|East Riding of Yorkshire"),
}
# What a reader corrected in the place links on 2026-11-25, with the reason. checked_links() applies it, so a rebuild cannot bring the error back.
# country -> regions whose "around" answer is dropped: the region lies in two wider regions, or the answer named a region that does not hold it.
REVIEWED_AROUND = {"PT": ("Aveiro", "Lisboa", "Santarém", "Setúbal", "Viseu"), "AR": ("La Pampa", "La Rioja", "Entre Ríos")}
# country -> county -> its region: the answers gave the region of before 2021 (these two MRC went from Montérégie to Estrie).
REVIEWED_REGIONS = {"QC": {"MRC de La Haute-Yamaska": "Estrie", "MRC de Brome-Missisquoi": "Estrie"}}
EXAMPLES_IN_PROMPT = 5
REGION_LINKS_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object",
        "properties": {"kind": {"type": "string", "enum": ["name", "code"]}, "value": {"type": "string"}, "inside": {"type": "array", "items": {"type": "string"}}},
        "required": ["kind", "value", "inside"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}
PLACE_LINKS_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object",
        "properties": {"city": {"type": "string"}, "postcode": {"type": "string"}, "region": {"type": "string"}, "county": {"type": "string"},
                       "quarters": {"type": "array", "items": {"type": "string"}}},
        "required": ["city", "postcode", "region", "county", "quarters"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}


def link_places(country: str) -> list[dict]:
    """The places of the place pool of a country whose postal code has the shape of the country, each town with its code once."""
    shape, places = re.compile(POSTCODE_SHAPE[country]), json.loads((COUNTRY_POOLS / f"{country}.json").read_text())["pools"]["place"]
    return list({(place["city"], place["postcode"]): place for place in places if shape.fullmatch(place["postcode"])}.values())


def strata_values(country: str, type_id: str) -> dict[str, list[str]]:
    """The values of a saved list of a country by stratum."""
    values: dict[str, list[str]] = {}
    for entry in read_scope(country)["lists"][type_id]["entries"]:
        values.setdefault(entry["stratum"], []).append(entry["value"])
    return values


def region_names(country: str) -> list[str]:
    """The names that a form of a country gives as the region of a home: the first level and the larger areas (the list of region_or_state), and the
    units below the first level that forms name (the stratum of district_or_county: départements, counties, provinces)."""
    regions, districts = strata_values(country, "region_or_state"), strata_values(country, "district_or_county")
    return regions.get("names", []) + regions.get("further_names", []) + districts.get(REGION_LEVEL_STRATUM, [])


def region_codes(country: str) -> list[str]:
    """The letter codes of the regions of a country."""
    return strata_values(country, "region_or_country_code_in_address_field").get("codes", [])


def link_level(country: str) -> str:
    """The word of a form of the country for the region of a home: the level of the links (Département, County, Provincia; State where forms name
    the first level)."""
    return (DISTRICT_LABELS[country].get(REGION_LEVEL) or REGION_LABELS[country]["names"])[0]


def regions_prompt(country: str) -> str:
    codes = region_codes(country)
    return "\n".join([
        place_text(country),
        "These are the regions of the country that forms and addresses name.",
        "Names: " + "; ".join(region_names(country)),
        "Codes: " + ("; ".join(codes) or "none"),
        "Give one item for every name and for every code:",
        '- "kind": "name" or "code". "value": the name or the code exactly as listed.',
        '- "inside" of a code: the one name of the list that the code stands for (OH -> Ohio). When the code names a smaller unit, the name of the list '
        "in which that unit lies (MI -> Lombardia).",
        '- "inside" of a name: every other name of the list whose area holds the whole area of this name (Kent -> England; Finistère -> Bretagne). '
        "An empty list when no other name of the list holds it.",
    ])


def places_prompt(country: str, places: list[dict]) -> str:
    districts, level = strata_values(country, "district_or_county"), link_level(country)
    unit, examples = COUNTY_LEVELS.get(country, ("the administrative unit between the town and the region", districts["county"][:EXAMPLES_IN_PROMPT])) or ("", ())
    county = (f'the name of {unit} of the town as documents of the country write it, with its local head word where people write one (the form of: '
              f'{"; ".join(examples)}). "" when the town has no such unit or the unit has the name of the town.') if unit else 'always "".'
    return "\n".join([
        place_text(country),
        "Say where each town of the list below lies. Give one item for each town, in the order of the list:",
        '- "city" and "postcode": exactly as given.',
        f'- "region": the {level} in which the town lies (the level that a form of the country calls "{level}"), written exactly as in this list when '
        f'the list holds it: {"; ".join(region_names(country))}.',
        f'- "county": {county}',
        f'- "quarters": up to {MAX_QUARTERS} real quarters, neighbourhoods or boroughs inside this town, as documents write them (the form of: '
        f'{"; ".join(districts["quarter"][:EXAMPLES_IN_PROMPT])}). An empty list for a town without well-known quarters: this is the case for most '
        "small towns. Never a quarter of another town.",
        "The third column is the region as an address of the pool abbreviates it; it may be empty.",
        "Towns (city | postcode | region in an address):",
        *(f'{place["city"]} | {place["postcode"]} | {place["region"]}' for place in places),
    ])


def _place_name(name: str, *taken: str) -> str:
    """A county or a quarter as the makers can use it: "" for a name that is too short to be found in a text, too long, or one of the taken names."""
    name = name.strip()
    usable = taxonomy.MIN_FREE_MATCH_LENGTH <= len(name) <= MAX_PLACE_NAME_LENGTH and name.casefold() not in {other.casefold() for other in taken}
    return name if usable else ""


def checked_links(country: str, prompts: list[dict]) -> dict:
    """The links of a country from the saved answers: "regions" (for a name of the region list the names around it, for a code its name) and "places"
    (the region, the county and the quarters of each place of the place pool), with the counts of what the checks dropped.

    A place whose pool region is a code of the region list takes the name of that code; the count region_differs_from_code says how often the
    answer for the place named another region. region_unlisted counts the places whose region the list does not hold. A county that is not of
    the level of the country (COUNTY_LEVELS, COUNTY_FORMS) is left out, and the corrections of a reader are applied (REVIEWED_AROUND,
    REVIEWED_REGIONS).
    """
    names, codes, dropped = set(region_names(country)), set(region_codes(country)), Counter()
    around: dict[str, list[str]] = {}
    of_code: dict[str, str] = {}
    for item in answers_of(prompts, REGIONS):
        holders = [name for name in dict.fromkeys(item["inside"]) if name in names and name != item["value"]]
        if item["kind"] == "code" and item["value"] in codes and len(holders) == 1:
            of_code[item["value"]] = holders[0]
        elif item["kind"] == "name" and item["value"] in names:
            around[item["value"]] = [] if item["value"] in REVIEWED_AROUND.get(country, ()) else holders
        else:
            dropped[f"region:{item['kind']}"] += 1
    asked = {(place["city"], place["postcode"]): place for place in link_places(country)}
    places: dict[tuple[str, str], dict] = {}
    differs = 0
    for item in answers_of(prompts, PLACES):
        key = (item["city"], item["postcode"])
        if key not in asked or key in places:
            dropped["place:not_asked_or_repeat"] += 1
            continue
        region, pool_region = item["region"].strip(), asked[key]["region"]
        if pool_region in of_code:
            differs += region != of_code[pool_region]
            region = of_code[pool_region]
        if not region:
            dropped["place:no_region"] += 1
            continue
        county = _place_name(item["county"], item["city"])
        no_level = country in COUNTY_LEVELS and COUNTY_LEVELS[country] is None
        if county and (no_level or country in COUNTY_FORMS and not COUNTY_FORMS[country].fullmatch(county)):
            dropped["county:not_the_level"] += 1
            county = ""
        region = REVIEWED_REGIONS.get(country, {}).get(county, region)
        quarters = list(dict.fromkeys(name for name in (_place_name(quarter, item["city"], county) for quarter in item["quarters"]) if name))[:MAX_QUARTERS]
        places[key] = {"city": item["city"], "postcode": item["postcode"], "region": region, "county": county, "quarters": quarters}
    counts = {"asked": len(asked), "places": len(places), "regions": len(around), "codes": len(of_code), "region_differs_from_code": differs,
              "region_unlisted": sum(place["region"] not in names for place in places.values()), "dropped": dict(sorted(dropped.items()))}
    return {"regions": {"around": around, "codes": of_code}, "places": list(places.values()), "counts": counts}


def build_links(client: anthropic.Anthropic, country: str, date: str, existing: dict | None) -> dict:
    """The record "place_links" of a country: one call for the regions, then calls of PLACES_PER_CALL places for the places that the record lacks."""
    record = existing or {"kind": "links", "model": SONNET, "date": date, "system": SYSTEM, "prompts": [], "usage": {}}
    prompts, usage = list(record["prompts"]), Counter(record["usage"])
    if not answers_of(prompts, REGIONS):
        prompts += ask_all(client, [regions_prompt(country)], REGION_LINKS_SCHEMA, REGIONS, usage)
    linked = {(place["city"], place["postcode"]) for place in checked_links(country, prompts)["places"]}
    missing = [place for place in link_places(country) if (place["city"], place["postcode"]) not in linked]
    asked = [places_prompt(country, missing[start:start + PLACES_PER_CALL]) for start in range(0, len(missing), PLACES_PER_CALL)]
    prompts += ask_all(client, asked, PLACE_LINKS_SCHEMA, PLACES, usage)
    return {**record, "date": date if asked else record["date"], "prompts": prompts, "usage": dict(usage), **checked_links(country, prompts)}


# ---- address parts: the names in the special forms of a home ----

MIN_PART_NAMES = 60  # per stratum
MAX_PART_LENGTH = 40
_HOUSES = ("names of houses that have no house number, as an address writes them in its first line (Rose Cottage, The Old Rectory, Hillcrest, {local}). "
           "Usual names that many houses of the country have; no name of a famous house")
_LANDMARKS = "short phrases that end a rural address by a landmark (frente a la iglesia, junto a la escuela, pasando el puente). No proper name and no number"
# country -> stratum -> (what to list, the shape of an entry). makers/common.py reads the names for the special forms of a home.
PART_STRATA = {
    "GB": {"house_names": (_HOUSES.format(local="Brook House"), r"[A-Z][A-Za-z' ]+")},
    "IE": {"house_names": (_HOUSES.format(local="Glenview, Teach na Mara"), r"[A-ZÁÉÍÓÚ][A-Za-záéíóúÁÉÍÓÚ' ]+")},
    "FR": {"lieux_dits": ("names of lieux-dits as an address writes them after the word « Lieu-dit » (Les Granges, La Croix Blanche, Le Moulin Neuf). Usual "
                          "names that many communes have, with their article", r"(?:Le |La |Les |L')[\w' -]+|[A-ZÉ][\w' -]+")},
    "CO": {"landmark_roads": ("real roads outside the towns as a rural address names them after « Km 12 » (vía La Calera, vía al Llano, autopista Norte, "
                              "vía Cajicá-Zipaquirá)", r"(?:vía|autopista|carretera|troncal|variante|transversal|avenida) [\w' .-]+"),
           "landmarks": (_LANDMARKS, r"[a-záéíóúñ ]+")},
    "MX": {"landmark_roads": ("roads outside the towns as a rural address names them after « Km 12 » (carretera federal 57, carretera estatal 15, camino "
                              "viejo a la presa, carretera libre a Tepic). Real numbers of federal highways",
                              r"(?i:(?:antigua )?(?:carretera|camino|autopista|libramiento|brecha)) [\w' .-]+"),
           "landmarks": (_LANDMARKS, r"[a-záéíóúñ ]+")},
    "BR": {"federal_highways": ("real federal highways of Brazil by their short name (BR-101, BR-116, BR-040)", r"BR-[0-4]\d\d")},
}


def parts_prompt(country: str, ask: str) -> str:
    return "\n".join([place_text(country), f"List {MIN_PART_NAMES + 20} entries: {ask}.", "Each entry is the name or the phrase alone, exactly as an address holds it."])


def checked_parts(country: str, prompts: list[dict]) -> dict:
    """The address parts of a country from the saved answers: the names of each stratum that have its shape, each once, with what was dropped."""
    names, dropped = {}, Counter()
    for stratum, (_, shape) in PART_STRATA[country].items():
        answered = [name.strip() for name in answers_of(prompts, stratum)]
        kept = list(dict.fromkeys(name for name in answered if len(name) <= MAX_PART_LENGTH and re.fullmatch(shape, name)))
        dropped[stratum] += len(answered) - len(kept)
        names[stratum] = kept
    return {"names": names, "counts": {**{stratum: len(kept) for stratum, kept in names.items()}, "dropped": dict(+dropped)}}


def build_parts(client: anthropic.Anthropic, country: str, date: str, existing: dict | None) -> dict:
    """The record "address_parts" of a country: one call for each stratum that the record lacks."""
    record = existing or {"kind": "names", "model": SONNET, "date": date, "system": SYSTEM, "prompts": [], "usage": {}}
    prompts, usage = list(record["prompts"]), Counter(record["usage"])
    for stratum, (ask_for, _) in PART_STRATA[country].items():
        if not answers_of(prompts, stratum):
            prompts += ask_all(client, [parts_prompt(country, ask_for)], VALUES_SCHEMA, stratum, usage)
            record = {**record, "date": date}
    return {**record, "prompts": prompts, "usage": dict(usage), **checked_parts(country, prompts)}


# ---- the firms of each trade ----
# The country pools hold 2 to 7 firms of a trade, so a phone bill showed the staff mailbox of a software firm. The pseudo list "trade_firms" of a
# country file holds invented firms of each trade of makers.common.TRADES; makers.common.companies_for reads them.
TRADE_FIRMS_ASKED, MIN_TRADE_FIRMS, MAX_FIRM_LENGTH = 24, 15, 60
# trade -> what to list
TRADE_KINDS = {
    "telecom": "phone and internet providers, cable and fibre network operators, mobile phone shops",
    "software": "software houses, IT service firms, web agencies and hosting firms",
    "health": "private health firms: dental and medical centres run as companies, opticians, physiotherapy centres, medical laboratories, home-care firms",
    "pharmacy": "pharmacies",
    "automotive": "garages, car dealers, tyre shops, body shops and car rental firms",
    "travel": "hotels, guest houses, travel agencies, restaurants, taxi and coach firms",
    "utilities": "local suppliers of electricity, gas, water and district heating, and the installers who work on their networks",
    "education": "private schools, tutoring firms, language schools, driving schools and training centres",
}
if set(TRADE_KINDS) != set(TRADES):
    raise ValueError(f"the trades of this module are not the trades of makers.common.TRADES: {sorted(set(TRADE_KINDS) ^ set(TRADES))}")
FIRMS_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object", "properties": {"trade": {"type": "string", "enum": list(TRADE_KINDS)}, "names": {"type": "array", "items": {"type": "string"}}},
        "required": ["trade", "names"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}
# Brands of real firms of these trades in the project countries: a name that holds one is not invented. Not complete.
REAL_TRADE_BRANDS = re.compile(
    r"\b(?:Vodafone|Orange|Telekom|Telef[oó]nica|Movistar|O2|EE|BT|Verizon|AT&T|T-Mobile|Sprint|Comcast|Xfinity|Rogers|Bell|Telus|Vidéotron|Videotron|"
    r"Swisscom|Sunrise|Salt|Proximus|Telenet|SFR|Bouygues|Free|TIM|WindTre|Wind|Iliad|Fastweb|MEO|NOS|Vivo|Claro|Oi|Telcel|Personal|Tigo|Optus|Telstra|"
    r"Eir|Three|Virgin|Sky|A1|Magenta|Drei|EDF|Engie|E\.ON|RWE|Vattenfall|EnBW|Iberdrola|Endesa|Naturgy|Enel|Eni|EDP|Galp|British Gas|Octopus|"
    r"Hydro-Québec|Microsoft|Google|Apple|Amazon|SAP|Oracle|IBM|Booking|Expedia|TUI|Hilton|Marriott|Accor|Ibis|Uber|Boots|CVS|Walgreens|Hertz|Avis|"
    r"Europcar|Sixt|Midas|Norauto|Berlitz|Kumon|Capgemini|Atos|Accenture|Infosys|Telmex|Izzi|Entel|Movilnet|Fibertel|Telecentro|Shaw|Cogeco|Spectrum|"
    r"Cox|Centrica|Scottish Power|SSE|Veolia|Suez|Totalenergies|Total|Repsol|Cepsa|Petrobras|Pemex|Ecopetrol|YPF)\b")


def firms_prompt(country: str, trades: list[str]) -> str:
    kinds = "\n".join(f"- {trade}: {TRADE_KINDS[trade]}" for trade in trades)
    return "\n".join([
        place_text(country),
        f"For each trade below list {TRADE_FIRMS_ASKED} names of small and middle-sized firms of the country, as they stand in a letterhead, on an invoice or "
        "in a company register.",
        kinds,
        "Every name is invented: never the name or the brand of a real company, and no name that differs from a real one by one word. Each name shows its "
        "trade by a word of the language, so that a reader sees what the firm does. About half of the names have a legal form that is usual in the "
        "country. Use many different places, surnames and fantasy words: no two names of one trade start with the same word. No title before a name of "
        "a person (Dr., Me, Avv., Don).",
    ])


def firm_fault(name: str, country: str) -> str:
    """The reason why a firm name is dropped, or ""."""
    if not taxonomy.MIN_FREE_MATCH_LENGTH <= len(name) <= MAX_FIRM_LENGTH or re.search(r"[\[\]{}:=\n]|\d{4,}", name):
        return "shape"
    if REAL_TRADE_BRANDS.search(name) or REAL_FINANCE_BRANDS.search(name):
        return "real_brand"
    pools = json.loads((COUNTRY_POOLS / f"{country}.json").read_text())["pools"]
    if names_its_owner(name, *pool_names(pools)):  # a title before a name, or a given name and a surname: the name of one person is PERSON_NAME (D28)
        return "person"
    return "in_country_pool" if name in pools["company"] else ""


def checked_firms(country: str, prompts: list[dict]) -> dict:
    """The firms of each trade of a country from the saved answers: the names that pass firm_fault, each once in the country, with what was dropped."""
    names, dropped, seen = {trade: [] for trade in TRADE_KINDS}, Counter(), set()
    for item in answers_of(prompts, TRADE_FIRMS):
        for name in (name.strip() for name in item["names"]):
            fault = firm_fault(name, country) or ("duplicate" if name.casefold() in seen else "")
            if fault:
                dropped[fault] += 1
            else:
                seen.add(name.casefold())
                names[item["trade"]].append(name)
    return {"names": names, "counts": {**{trade: len(kept) for trade, kept in names.items()}, "dropped": dict(dropped)}}


def build_firms(client: anthropic.Anthropic, country: str, date: str, existing: dict | None) -> dict:
    """The record "trade_firms" of a country: one call for all the trades that have fewer than MIN_TRADE_FIRMS names."""
    record = existing or {"kind": "names", "model": SONNET, "date": date, "system": SYSTEM, "prompts": [], "usage": {}}
    prompts, usage = list(record["prompts"]), Counter(record["usage"])
    short = [trade for trade, kept in checked_firms(country, prompts)["names"].items() if len(kept) < MIN_TRADE_FIRMS]
    if short:
        prompts += ask_all(client, [firms_prompt(country, short)], FIRMS_SCHEMA, TRADE_FIRMS, usage)
        record = {**record, "date": date}
    return {**record, "prompts": prompts, "usage": dict(usage), **checked_firms(country, prompts)}


def recheck(record: dict, pool: Pool, scope: str) -> dict:
    """Apply the checks and the corrections of this module to a saved list again, without a model call: drop what fails now and count it."""
    language, strata = language_of(scope), {stratum.key: stratum for stratum in pool.lang + pool.country}
    dropped, fixed, entries = Counter(record["counts"]["dropped"]), Counter(record["counts"]["fixed"]), []
    for saved in record["entries"]:
        stratum = strata[saved["stratum"]]
        entry = {**saved, "format": stratum.format}
        if pool.kind == "placed":
            entry = {**entry, "sex": stratum.sex or saved["sex"], "labels": label_id(pool.type_id, stratum)}
        fixed["entry_sex_set"] += entry.get("sex") != saved.get("sex")
        fault = (value_fault(SLOT.sub("x", entry["value"]), language, pool.names) or list_fault(pool, entry["value"], entry["stratum"], scope)
                 or piece_fault(pool, entry["value"], language))
        if not fault and reviewed_out(scope, pool.type_id, entry["value"]):
            fault = "reviewed_out"
        kept = []
        for carrier in entry.get("carriers", ()):
            carrier_reason = carrier_fault(carrier["text"], carrier["sex"], entry, language, pool.names) or span_fault(pool, carrier["text"], language)
            if carrier_reason:
                dropped[f"carrier:{carrier_reason}"] += 1
            else:
                kept.append(carrier)
        if pool.kind == "placed":
            entry = {**entry, "carriers": with_agreement({**entry, "carriers": kept}, language, pool.names, fixed)}
            if not fault and saved["carriers"] and not entry["carriers"]:
                fault = "no_carrier"
        if fault:
            dropped[f"entry:{fault}"] += 1
        else:
            entries.append(entry)
    return {**record, "entries": entries, "counts": counts_of(entries, dropped, +fixed)}


def recheck_labels(record: dict, language: str) -> dict:
    """Apply the label checks of today to the saved field labels of a language, and leave out the label ids that the catalog no longer has and
    those that the checks leave with fewer than MIN_LABELS labels: the next run of the builder asks them again (is_complete)."""
    dropped, subjects = Counter(record["counts"]["dropped"]), label_subjects(language)
    checked = {label_key: kept_labels(language, label_key, saved, dropped) for label_key, saved in record["labels"].items() if label_key in subjects}
    labels = {label_key: kept for label_key, kept in checked.items() if len(kept) >= MIN_LABELS}
    dropped["label_id"] += len(record["labels"]) - len(checked)
    dropped["label_id_short"] += len(checked) - len(labels)
    return {**record, "labels": labels, "counts": {**record["counts"], "labels": sum(len(kept) for kept in labels.values()), "dropped": dict(+dropped)}}


def recheck_files(scopes: list[str], type_ids: list[str]) -> None:
    for scope in scopes:
        saved = read_scope(scope)
        for list_id, record in saved["lists"].items():
            if list_id not in type_ids:
                continue
            if list_id == PLACE_LINKS:
                checked = {**record, **checked_links(scope, record["prompts"])}
            elif list_id == ADDRESS_PARTS:
                checked = {**record, **checked_parts(scope, record["prompts"])}
            elif list_id == TRADE_FIRMS:
                checked = {**record, **checked_firms(scope, record["prompts"])}
            elif list_id == FIELD_LABELS:
                checked = with_type_labels(recheck_labels(record, scope), scope, record["prompts"])
            else:
                checked = recheck(record, POOL[list_id], scope)
            if checked["counts"] != record["counts"]:
                print(scope, list_id, "before:", record["counts"], "after:", checked["counts"], flush=True)
            saved["lists"][list_id] = checked
        write_scope(scope, saved)


def write_scope(scope: str, saved: dict) -> None:
    """Write the file of a scope in one step: a reader (a test, a sheet build of another process) never sees half a file."""
    path = scope_file(scope)
    partial = path.with_name(f".{path.name}.partial")
    partial.write_text(json.dumps(saved, ensure_ascii=False, indent=1))
    os.replace(partial, path)


def read_scope(scope: str) -> dict:
    path = scope_file(scope)
    return json.loads(path.read_text()) if path.exists() else {"scope": scope, "level": "language" if is_language(scope) else "country", "lists": {}}


def is_complete(record: dict | None, list_id: str, scope: str) -> bool:
    """True if a list holds every stratum of the catalog (the field labels: every label key, MIN_TYPE_LABELS labels of every entity type, a written
    label for every kind of number of a type with kinds, and a verdict of the judge on every label of two or more classes)."""
    if record is None:
        return False
    if list_id == PLACE_LINKS:
        return bool(record["regions"]["around"]) and len(record["places"]) == len(link_places(scope))
    if list_id == ADDRESS_PARTS:
        return all(len(record["names"].get(stratum, ())) >= MIN_PART_NAMES for stratum in PART_STRATA[scope])
    if list_id == TRADE_FIRMS:
        return all(len(record["names"].get(trade, ())) >= MIN_TRADE_FIRMS for trade in TRADE_KINDS)
    if list_id == FIELD_LABELS:
        if not set(label_subjects(scope)) <= set(record["labels"]):
            return False
        checked = checked_type_labels(scope, record["prompts"], record["labels"])
        return not short_types(scope, checked.labels) and not checked.unjudged
    return {stratum.key for stratum in strata_of(POOL[list_id], scope)} <= {asked["stratum"] for asked in record["prompts"]}


def jobs_for(scopes: list[str], type_ids: list[str], rebuild: bool, files: dict[str, dict]) -> list[tuple[str, str]]:
    """The (scope, list id) pairs to build: every list of the catalog that the files do not hold in full."""
    jobs = []
    for scope in scopes:
        wanted = [pool.type_id for pool in POOLS if strata_of(pool, scope)] + ([FIELD_LABELS] if is_language(scope) else [PLACE_LINKS, TRADE_FIRMS])
        wanted += [ADDRESS_PARTS] if scope in PART_STRATA else []
        jobs += [(scope, list_id) for list_id in wanted
                 if list_id in type_ids and (rebuild or not is_complete(files[scope]["lists"].get(list_id), list_id, scope))]
    return jobs


def main() -> None:
    all_scopes = list(LANGUAGE_NAMES) + list(taxonomy.COUNTRY_KEYS)
    all_lists = [pool.type_id for pool in POOLS] + [FIELD_LABELS, PLACE_LINKS, ADDRESS_PARTS, TRADE_FIRMS]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--date", required=True, help="the date of the build, written into every list (YYYY-MM-DD)")
    parser.add_argument("--scopes", nargs="+", default=all_scopes, choices=all_scopes, metavar="SCOPE", help="languages and countries to build (default: all)")
    parser.add_argument("--types", nargs="+", default=all_lists, choices=all_lists, metavar="TYPE", help="lists to build (default: all)")
    parser.add_argument("--rebuild", action="store_true", help="build the chosen lists again and replace them")
    parser.add_argument("--recheck", action="store_true", help="no model call: apply the checks of today to the saved lists and drop what fails")
    parser.add_argument("--workers", type=int, default=4, help="parallel calls; another job shares the API")
    args = parser.parse_args()
    WIDE_POOLS.mkdir(parents=True, exist_ok=True)
    if args.recheck:
        recheck_files(args.scopes, args.types)
        return
    client = anthropic.Anthropic(max_retries=8)
    files = {scope: read_scope(scope) for scope in args.scopes}
    jobs = jobs_for(args.scopes, args.types, args.rebuild, files)
    total, failures = Counter(), []

    def build(scope: str, list_id: str) -> dict:
        existing = None if args.rebuild else files[scope]["lists"].get(list_id)
        if list_id == PLACE_LINKS:
            return build_links(client, scope, args.date, existing)
        if list_id == ADDRESS_PARTS:
            return build_parts(client, scope, args.date, existing)
        if list_id == TRADE_FIRMS:
            return build_firms(client, scope, args.date, existing)
        return build_labels(client, scope, args.date, existing) if list_id == FIELD_LABELS else build_list(client, POOL[list_id], scope, args.date, existing)

    with ThreadPoolExecutor(args.workers) as executor:
        futures = {executor.submit(build, scope, list_id): (scope, list_id) for scope, list_id in jobs}
        for future in as_completed(futures):
            scope, list_id = futures[future]
            if future.exception() is not None:
                failures.append(f"{scope} {list_id}")
                print("FAILED", scope, list_id, repr(future.exception()), flush=True)
                continue
            record = future.result()
            total.update(record["usage"])
            if not args.rebuild:  # a record with new strata also counts the calls of its old strata
                total.subtract(files[scope]["lists"].get(list_id, {"usage": {}})["usage"])
            files[scope]["lists"][list_id] = record
            write_scope(scope, files[scope])
            print(scope, list_id, record["model"], record["counts"], record["usage"], flush=True)
            if not is_complete(record, list_id, scope):
                failures.append(f"{scope} {list_id}")
                print("INCOMPLETE", scope, list_id, flush=True)
    print("total usage of this run:", dict(total), flush=True)
    if failures:
        sys.exit(f"{len(failures)} lists failed or are not complete ({', '.join(failures)}); run the command again to build them")


if __name__ == "__main__":
    main()
