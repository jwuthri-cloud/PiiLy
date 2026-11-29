"""Makers of the entity types with source "pool": names, addresses, places, organisations and the sensitive terms.

Two supplies, no model call:
- context.pools, the country pools of pools.py: given names, surnames, streets, places with real postal codes,
  companies. The names of the person come from context.person.
- the lists of data/synth/pools_wide, built once by wide_pools.py: one list per entity type and language
  (lang_<code>.json) and one per country (<COUNTRY>.json). A document draws from both.

Where a maker works (serves=): only where the language of the document is the language of the country, because
the lists and the field labels are built per language and per country of that language. A list type is served
where its lists give every person a value on every layout.

Text, carrier and cue:
- On a field or cell layout the value stands under a field label, which is the cue: "label: value" when the value
  needs a carrier (a placed type, a short value), else the value as its own text. The label comes from
  common.field_label(), or from the labels of the stratum of a list entry, or from a table of this module where one
  list of labels does not fit every country or every format (regions, school classes, PZN, dependent children).
- Else a placed value stands in a phrase: a phrase of its list entry, which holds the value in the form that the
  phrase needs ("wegen [Diebstahls] angeklagt") and fits the sex of the person, or a phrase of CARRIERS. The cue
  of a phrase is its words before or after the value: the writer copies the phrase, so the cue stands in the
  sentence of the value. An entry and a phrase carry the sex they fit (F, M or any).
- An entry without field labels (a payslip term: its real field holds an amount) is not used on a field or cell
  layout. An entry without phrases (a code of a form) is not used in running text. A term that every phrase of
  its entry denies ("has no [convictions]") has no field labels: alone under a label it would state the opposite.
- An entity type with evidence "cue" has a cue on every layout. A type with evidence "shape" that is its own text
  in running text has none.

Agreement: every place value of one person (full address, street line, postal code, town, district or county,
region or state, country of residence) is a part of the one home of the person (common.home), on every layout.
The region is the entry of the list that names the region of the home, its code or a wider region around it
(_home_region); the district is the county or the one quarter of the home (district_or_county); the country is
the country of the document, and another country only in a phrase about a stay or a journey (country). The
border between REGION_OR_COUNTRY and LOCATION (decision S05): the region is a first-level region of the state (the
list of region_or_state holds no other name); where a form of the country names a unit below it as the region of
a home (a département, a county, a province of Spain), that unit is a district (district_or_county, level
REGION_LEVEL) and the region is the first-level region around it. The letter code of a region and the ISO code of
the country stand only under a field label (region_or_country_code): never in running text. The
middle name, the former name, the nickname, the network name of the household and the statuses that a person
has once (ONCE_TYPES) come from generators seeded by the person (common.owned). Two makers that are called for
one person agree. A place of birth and the seat of an organisation are other places.

The document (Context.document_type, Context.label_style): a field label is one that the sheet can show
(common.labels_for: no word of another domain, the label style of the sheet). An organisation, a firm, a public
body or a profession is one that documents of the domain name: by the stratum of its list entry
(STRATUM_DOMAINS), by the trade in the name of a pool company (common.companies_for), by the kind for a party
or a union (UNION_OR_PARTY_DOMAINS). Unfit when nothing fits. A value that is made outside a sheet takes any.
The name of a party or a union beside a membership of the person on the sheet is the organisation of that
membership and has the class POLITICAL_OR_UNION (union_or_party_name).

Agreement inside one column (Context.column holds the entity type): the value has the format, the field label and
the way of writing of the first row.
- What the maker chooses, it chooses like the first row: the form of a postal code (ZIP+4, with a country prefix,
  without hyphen), upper case, the middle initial, the order of street and number (common.Way), and the list entry
  or the pool name among those with the format and a field label of the first row.
- What the person brings is not written in another way: a surname with a particle, a town of two words, a postal
  code of London or a home with a house name stand in the column as they are. Made.format of such a row is the
  format of the first row (_brought), because make() takes one format per column.
- Unfit when no value of the person can stand under the label of the first row.

The age of the person (Context.person.birth, Context.today): a value that the person cannot have at that age raises
Unfit. A school class fits the age (SCHOOL_AGES); a university under 17, a degree under 17, a title before the surname
under 16 (common.TITLE_AGE), a status of adult life under 16, an offence under the age of criminal responsibility of
the country (common.CRIMINAL_AGE), a status or a benefit of adult law, a home for old people and a prison under 18
(common.ADULT_AGE) and a religion under 6 are not made (MIN_AGES).

Agreement of the facts of one person. The label follows the entry: in a list whose strata mix kinds (ENTRY_KINDS) a
label that names a kind carries only an entry of that kind ("Test diagnostique" no removal of a mole). The health
values of one person (diagnosis code, diagnosis, drug, procedure) fit one group of illnesses, the age and the sex of
the person (common.of_the_patient, SEXED_CODES, CODE_AGES). An employment status and a job title fit the age
(ENTRY_AGES: no pensioner of 20, no head teacher of 18) and each other (common.has_work). A greeting with the given
name stands only where people write to each other (GREETING_LAYOUTS).

One coherent profile per person (the lead's decisions D20 and D21). A reproductive status fits the sex and the age (ENTRY_SEXES,
ENTRY_AGES). The employment status, a job title, a pension of old age, a home for old people and a legal status without capacity do not
contradict each other, in both directions (STATUS_RULES, common.has_work). The nationality beside a document that only a national holds
is the one of the state of that document. A gender column of a record set has one way of writing in all its rows (_in_gender_style).
An organisation with a town or a region in its name is one of the region of the home (_at_home; D19), and no company holds the name of
its owner (common.names_its_owner; D28).

Label space v2 (build round 5). The kinds of health fact that the writer alone writes rarely are planted from lists (LISTED_PLACED_TYPES):
substance use, psychotherapy and self-harm, genetic findings, sick leave, administrative health statuses. Three types have a maker of their own:
the disease of a relative (family_history_condition: a condition of the list of diagnoses after a relation noun, which stays outside the
span), and the two memberships (self_help_group_membership, religious_membership: the body is the span, with the class of the category).
A new list has no field labels before the label run of the builder (wide_pools, list "field_labels"): its type is not served until then
(_labelled). Nine of the new lists hold two unlike halves under one label id (a contraception method and a fertility treatment, a directive
and a donor status): the label of one half carries no entry of the other (ENTRY_KINDS). A tobacco value with a number of years fits the age
of the person (_smoked_since).

A list of a language serves all its countries. What another country spells or says differently is not used: an
entry, a phrase or a field label with a spelling or a word of FOREIGN_SPELLING, and Swiss documents get "ss" for
"ß". The patterns hold the frequent stems, not every word.

Made.format: the description of the taxonomy format that the value has, when the taxonomy offers that format to
the country and the language of the document (taxonomy.formats_for). Else a short name: one of OWN_FORMATS for
the values that code builds, the stratum of the list for a list entry ("official", "brands").
"""

from __future__ import annotations

import dataclasses
import functools
import json
import random
import re
import string
from dataclasses import dataclass
from pathlib import Path

from .. import gazetteer, taxonomy
from . import Context, Made, Part, Serves, Unfit, common, contact, government, inside, labels_in_style, maker, registry_finance, whole

WIDE_POOLS = common.WIDE_POOLS
FIELD_LABELS = "field_labels"
SLOT = re.compile(r"\{[^{}]*\}")
EXPORT_KEY = re.compile(r"[a-z][A-Za-z0-9_.-]*")  # a column name or a JSON key: no space, starts in lower case
FIELD_SEPARATOR = {"fr": " : "}  # French puts a space before the colon
EDGE_PUNCTUATION = " \t:;,()«»\"“”/–—-"  # not part of the cue of a phrase; a full stop stays at the end of a cue before the value ("geb.", "Sr.")
ANY = "any"
FORM_FIELD = "form field"  # the description of the taxonomy format of a value under its field label
MIN_DISTINCT_FROM_LABEL = 4  # a value of this length or more must not stand in its field label in any case ("Union dues: union dues")
_ISE = "organ|hospital|immun|natural|author|steril|recogn|special|stabil|catheter|unauthor|mobil|criminal|legal|union"
BRITISH_SPELLING = re.compile(
    r"\b(?:mum|mummy|nan|gran|mates?|jab|GP|A&E|solicitors?|A-levels?|GCSEs?|Vauxhall)\b|aemi|haem|oedem|oesoph|tumour|colour|paediatr|orthopaed|gynaecol|"
    r"anaesth|rrhoea|coeliac|drink[- ]driv|"
    r"foet|\bcentre|behaviour|\blabour|defence|offence|\blicence\b|\bprogramme\b|counselling|practising|caesar|oestro|faec|theatre|\blitre|fibre|"
    rf"(?:{_ISE})is(?:e|ed|es|ing|ation)\b|(?:paraly|dialy|analy)s(?:e|ed|ing)\b"
)
AMERICAN_SPELLING = re.compile(
    r"\b(?:mom|mommy|ER|attorneys?)\b|\banemi|hemorrh|\bhemo(?:philia|chromatosis|globin|dialysis|lytic)|\bedema|\besophag|tumor\b|\bcolor(?:s|ed|ful)?\b|"
    r"\bpediatr|orthoped|gynecol|\banesth|rrhea\b|\bceliac|\bcenter\b|behavior|\blabor\b|defense|offense|counseling|practicing|leukemi|\bcesarean|"
    rf"\bestrogen|\bfecal|theater|\bliter\b|\bfiber|(?:{_ISE})iz(?:e|ed|es|ing|ation)\b|(?:paraly|dialy|analy)z(?:e|ed|ing)\b"
)
# Brazil writes ê and ô before m or n and a vowel (gênero, econômico), Portugal é and ó (género, económico); fêmea and estômago are common to both.
BRAZILIAN_SPELLING = re.compile(
    r"(?<!est)ô(?=[mn][aeiou])|(?<!f)ê(?=[mn][aeiou])|câncer|registr|cadastr|\bequipe\b|infarto|\bfato\b|contato|úmid|usuári|\besporte|planejament|"
    r"aposentad|caminhoneir|\bAIDS\b|\bbebê|polon[eê]s|\btrem\b|\b[Aa]pelido\b|inadimpl"  # "apelido" is the surname in Portugal
)
EUROPEAN_PORTUGUESE_SPELLING = re.compile(
    r"[éó](?=[mn][aeiou])|cancro|regist(?!r)|\bequipa\b|enfarte|\bfacto\b|contacto|húmid|\butente|utilizador|desporto|planeament|camionista|\bSIDA\b|"
    r"\bbebé|polac[oa]|comboio|telemóvel|desfibrilhador|autocarro|\becrã|\bficheiro|"
    r"nome e apelido|nome próprio|"  # field labels: in Brazil "apelido" is a nickname and the given name is the "primeiro nome" or "prenome"
    r"\bd[oa]s? doentes?\b"  # "N.º da conta do doente": the patient of a Brazilian form is "o paciente"; a person who is ill is "doente" in both
)
# Words of one country in the lists of Spanish, French and German (measured on the lists of 2026-11-24). Mexico says "coche", Argentina and
# Colombia do not; Quebec keeps "orthophoniste"; Switzerland keeps "krankgeschrieben".
_SPAIN_WORDS = r"\b(?:ictus|analítica|logopeda|móvil|ordenador)\b|\ben paro\b"
SPAIN_SPELLING = re.compile(_SPAIN_WORDS)
SPAIN_SPELLING_AND_COCHE = re.compile(_SPAIN_WORDS + r"|\bcoche\b")
LATIN_AMERICAN_SPELLING = re.compile(r"\b(?:carro|celular|computadora)\b|fonoaudiólog|kinesiólog")
_FRANCE_WORDS = r"\bbac\b|\blycée"
FRANCE_SPELLING = re.compile(_FRANCE_WORDS + r"|orthophoniste")
FRANCE_SPELLING_FOR_QUEBEC = re.compile(_FRANCE_WORDS + r"|arrêt maladie|\bkiné\b")
_GERMANY_WORDS = r"\bHartz\b|\bAbitur|\bAzubi"
GERMANY_SPELLING_FOR_AUSTRIA = re.compile(_GERMANY_WORDS + r"|krankgeschrieben")
GERMANY_SPELLING_FOR_SWITZERLAND = re.compile(_GERMANY_WORDS + r"|Führerschein")
AUSTRIAN_SWISS_SPELLING = re.compile(r"\bMatura\b|\bSpital\b")
# country -> the spellings and words of other countries of its language. Canada writes both English forms.
FOREIGN_SPELLING = {
    "US": BRITISH_SPELLING, "GB": AMERICAN_SPELLING, "IE": AMERICAN_SPELLING, "AU": AMERICAN_SPELLING, "PT": BRAZILIAN_SPELLING,
    "BR": EUROPEAN_PORTUGUESE_SPELLING, "ES": LATIN_AMERICAN_SPELLING, "MX": SPAIN_SPELLING, "AR": SPAIN_SPELLING_AND_COCHE,
    "CO": SPAIN_SPELLING_AND_COCHE, "BE": FRANCE_SPELLING, "CH_FR": FRANCE_SPELLING, "QC": FRANCE_SPELLING_FOR_QUEBEC, "DE": AUSTRIAN_SWISS_SPELLING,
    "AT": GERMANY_SPELLING_FOR_AUSTRIA, "CH_DE": GERMANY_SPELLING_FOR_SWITZERLAND,
}
NO_ESZETT = ("CH_DE",)  # Swiss Standard German has no ß

# ---- hand-written phrases of the values that come from the country pools ----
# kind -> language -> phrases (template, sex). "{v}" is the value.
CARRIERS: dict[str, dict[str, tuple[tuple[str, str], ...]]] = {
    "given": {
        "en": (("Hi {v}", ANY), ("thanks {v}", ANY)), "fr": (("Bonjour {v}", ANY), ("Salut {v}", ANY)), "es": (("Hola {v}", ANY), ("Gracias {v}", ANY)),
        "de": (("Hallo {v}", ANY), ("Danke {v}", ANY)), "it": (("Ciao {v}", ANY), ("Grazie {v}", ANY)), "pt": (("Olá {v}", ANY), ("Obrigado {v}", ANY)),
    },
    "family": {
        "en": (("Ms {v}", "F"), ("Mrs {v}", "F"), ("Mr {v}", "M")),
        "fr": (("Mme {v}", "F"), ("Madame {v}", "F"), ("M. {v}", "M"), ("Monsieur {v}", "M")),
        "es": (("Sra. {v}", "F"), ("señora {v}", "F"), ("Sr. {v}", "M"), ("señor {v}", "M")),
        "de": (("Frau {v}", "F"), ("Herr {v}", "M"), ("Herrn {v}", "M")),
        "it": (("Sig.ra {v}", "F"), ("signora {v}", "F"), ("Sig. {v}", "M"), ("signor {v}", "M")),
        "pt": (("Sra. {v}", "F"), ("senhora {v}", "F"), ("Sr. {v}", "M"), ("senhor {v}", "M")),
    },
    "former": {
        "en": (("née {v}", "F"), ("formerly {v}", ANY)), "fr": (("née {v}", "F"), ("né {v}", "M")),
        "es": (("de soltera {v}", "F"), ("apellido de nacimiento {v}", ANY)), "de": (("geb. {v}", ANY), ("geborene {v}", "F"), ("geborener {v}", "M")),
        "it": (("nata {v}", "F"), ("nato {v}", "M")), "pt": (("nascida {v}", "F"), ("nome de nascimento {v}", ANY)),
    },
    "middle": {"en": (("middle name {v}", ANY),)},
    "city": {
        "en": (("in {v}", ANY), ("from {v}", ANY)), "fr": (("à {v}", ANY),), "es": (("en {v}", ANY),), "de": (("in {v}", ANY), ("aus {v}", ANY)),
        "it": (("a {v}", ANY),), "pt": (("cidade de {v}", ANY),),
    },
    "birth": {
        "en": (("born in {v}", ANY),), "fr": (("née à {v}", "F"), ("né à {v}", "M")), "es": (("nacida en {v}", "F"), ("nacido en {v}", "M")),
        "de": (("geboren in {v}", ANY),), "it": (("nata a {v}", "F"), ("nato a {v}", "M")),
        "pt": (("naturalidade: {v}", ANY), ("local de nascimento: {v}", ANY)),
    },
    "party": {
        "en": (("the {v} party", ANY),), "fr": (("le parti {v}", ANY),), "es": (("el partido {v}", ANY),), "de": (("die Partei {v}", ANY),),
        "it": (("il partito {v}", ANY),), "pt": (("o partido {v}", ANY),),
    },
    "union": {
        "en": (("the {v} union", ANY),), "fr": (("le syndicat {v}", ANY),), "es": (("el sindicato {v}", ANY),), "de": (("die Gewerkschaft {v}", ANY),),
        "it": (("il sindacato {v}", ANY),), "pt": (("o sindicato {v}", ANY),),
    },
    # The number of dependent children; the phrases need a number above 1.
    "dependants": {
        "en": (("{v} dependent children", ANY),), "fr": (("{v} enfants à charge", ANY),), "es": (("{v} hijos a cargo", ANY),),
        "de": (("{v} unterhaltsberechtigte Kinder", ANY),), "it": (("{v} figli a carico", ANY),), "pt": (("{v} filhos dependentes", ANY),),
    },
    "icd10": {
        "en": (("ICD-10 {v}", ANY), ("Dx code {v}", ANY)), "fr": (("CIM-10 {v}", ANY), ("code CIM-10 {v}", ANY)),
        "es": (("CIE-10 {v}", ANY), ("código CIE-10 {v}", ANY)), "de": (("ICD-10 {v}", ANY), ("Diagnoseschlüssel {v}", ANY)),
        "it": (("ICD-10 {v}", ANY), ("codice ICD-10 {v}", ANY)), "pt": (("CID-10 {v}", ANY), ("código CID-10 {v}", ANY)),
    },
    # The membership of a self-help group and of a religious community: the name of the body is the value. The phrases need no article
    # before the name, because the gender of a name is not known ("Paroisse Saint-Martin", "Centre islamique").
    "self_help_group": {
        "en": (("member of {v}", ANY), ("attends {v} meetings", ANY), ("goes to {v}", ANY)),
        "fr": (("membre du groupe d'entraide {v}", ANY), ("participe aux réunions du groupe {v}", ANY)),
        "es": (("miembro del grupo de ayuda mutua {v}", ANY), ("asiste a las reuniones del grupo {v}", ANY)),
        "de": (("Mitglied der Selbsthilfegruppe {v}", ANY), ("besucht die Selbsthilfegruppe {v}", ANY)),
        "it": (("membro del gruppo di auto-aiuto {v}", ANY), ("frequenta il gruppo di auto-aiuto {v}", ANY)),
        "pt": (("membro do grupo de ajuda mútua {v}", ANY), ("frequenta as reuniões do grupo {v}", ANY)),
    },
    "religious_member": {
        "en": (("member of {v}", ANY), ("belongs to {v}", ANY), ("{v}, where he is a member", "M"), ("{v}, where she is a member", "F")),
        "fr": (("appartient à la communauté religieuse {v}", ANY), ("{v}, dont il est membre", "M"), ("{v}, dont elle est membre", "F")),
        "es": (("pertenece a la comunidad religiosa {v}", ANY), ("{v}, donde es miembro", ANY)),
        "de": (("Mitglied der Religionsgemeinschaft {v}", ANY), ("{v}, wo er Mitglied ist", "M"), ("{v}, wo sie Mitglied ist", "F")),
        "it": (("appartiene alla comunità religiosa {v}", ANY), ("{v}, di cui è membro", ANY)),
        "pt": (("pertence à comunidade religiosa {v}", ANY), ("{v}, de que é membro", ANY)),
    },
}
# The phrases of family_history_condition: language -> (template, the sex of the relative that the phrase names). The relation noun stands
# outside the value. Each phrase takes the condition in the form of a field value (after a colon, or after a word that needs no article).
FAMILY_HISTORY = {
    "en": (("mother had {v}", "F"), ("father had {v}", "M"), ("sister diagnosed with {v}", "F"), ("brother diagnosed with {v}", "M"),
           ("family history of {v}", ANY), ("FHx: {v}", ANY)),
    "fr": (("mère suivie pour {v}", "F"), ("père suivi pour {v}", "M"), ("antécédents familiaux : {v} (mère)", "F"),
           ("antécédents familiaux : {v} (père)", "M"), ("ATCD familiaux : {v}", ANY)),
    "es": (("madre con {v}", "F"), ("padre con {v}", "M"), ("hermana con {v}", "F"), ("antecedentes familiares: {v} (padre)", "M"),
           ("antecedentes familiares: {v}", ANY)),
    "de": (("Mutter: {v}", "F"), ("Vater: {v}", "M"), ("Familienanamnese: {v} (Mutter)", "F"), ("Familienanamnese: {v} (Vater)", "M"),
           ("Familienanamnese: {v}", ANY)),
    "it": (("madre con {v}", "F"), ("padre con {v}", "M"), ("sorella con {v}", "F"), ("anamnesi familiare: {v} (padre)", "M"),
           ("familiarità per {v}", ANY)),
    "pt": (("mãe com {v}", "F"), ("pai com {v}", "M"), ("irmã com {v}", "F"), ("antecedentes familiares: {v} (pai)", "M"),
           ("antecedentes familiares: {v}", ANY)),
}
# The strata of the list of diagnosis_or_condition whose entries a family history names: the diseases of the heart, the vessels and the
# metabolism, the cancers and the diseases of the blood. Not symptoms, not chart shorthand, and not the strata that hold everyday complaints
# (review of wave 2: 117 of 2,400 draws were "family history of sciatica", "acouphènes", "hemorroides (padre)").
FAMILY_HISTORY_STRATA = frozenset({"cardio_metabolic", "cancer_blood"})
# The phrases of a short given name are greetings ("Hi Omar", "Ciao Omar"): they stand where people write to each other (these layouts, and the
# documents of private life), not in a decision of an office or in a report.
GREETING_LAYOUTS = frozenset({"chat", "short_text", "email", "transcript", "subtitle", "prompt"})
# Field labels that this module holds: the label names one format or one level, so the labels of the entity type do not fit.
DEPENDANTS_LABELS = {
    "en": ("Dependants", "Dependents", "Number of children"), "fr": ("Enfants à charge", "Nombre d'enfants", "Personnes à charge"),
    "es": ("Hijos a cargo", "Número de hijos", "Personas a cargo"), "de": ("Kinder", "Anzahl Kinder", "Unterhaltsberechtigte Kinder"),
    "it": ("Figli a carico", "Numero di figli", "Persone a carico"), "pt": ("Dependentes", "Número de filhos", "Número de dependentes"),
}
MOTHER_MAIDEN_NAME = {
    "en": "Mother's maiden name", "fr": "Nom de jeune fille de la mère", "es": "Apellido de soltera de la madre", "de": "Mädchenname der Mutter",
    "it": "Cognome da nubile della madre", "pt": "Nome de solteira da mãe",
}
PZN_LABELS = ("PZN", "Pharmazentralnummer")
MEMBERSHIP_TYPES = {"party": "political_party_membership", "union": "trade_union_membership"}  # kind of union_or_party_name -> its membership type
# The words that show the kind of a label of union_or_party_name: a union does not stand under "Name of party".
KIND_WORDS = {"party": re.compile(r"\bpart[iy]|\bpartei|polit", re.IGNORECASE), "union": re.compile(r"union|s[iy]ndic|sindac|gewerkschaft", re.IGNORECASE)}
INITIAL_LABEL = re.compile(r"initial|^M\.?I\.?$", re.IGNORECASE)  # a label of person_middle_name that holds the initial, not the name


def _words(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.IGNORECASE)


# The kinds of organisation inside a list of names: entity type -> kind -> the words that show the kind in a field label and in a name, in the
# six languages. A field label that names kinds carries only a name that shows all of them ("Prison" carries no nursing home, "Tribunal" no
# ministry, "Farmacia" no notary); a label that names no kind ("Facility name", "Organismo") carries every name (_name_labels). The lists mix
# kinds inside a stratum (a women's refuge beside the homes for old people, an architect beside the law firms), so the stratum does not say it.
ORGANISATION_KINDS = {
    "care_or_custody_facility_name": {
        "care": common.CARE_HOME,
        "custody": _words(r"prison|correction|detention|jail|penitent|pénitent|détention|maison d'arrêt|maison centrale|rétention|cárcel|carcel|penitenc|reclus|"
                          r"internamiento|detención|\bjva\b|justizvollzug|anstalt|circondariale|\bcpr\b|prisional|pres[ií]dio|detenção|penal|\bhmp\b|"
                          r"\bhmyoi\b|remand|gefängnis|haft|centre fermé|readaptación social|reinserción social|reclusorio"),
        "shelter": _words(r"shelter|hébergement|foyer|accueil|acogida|casa hogar|refugio|unterkunft|accoglienza|abrigo|acolhimento"),
        "minors": _words(r"menores|mineurs|minori|juvenil|jugend|youth"),
    },
    "public_body_name": {
        "court": _words(r"court|tribuna|juridiction|juzgado|judicial|audiencia|gericht|\bcorte\b|\bcour\b|giudice|conseil de prud"),
        "council": _words(r"council|ayuntamiento|mairie|\bcomune\b|câmara municipal|prefeitura|alcald|municipalidad"),
        "ministry": _words(r"\bminist|department|secretar[ií]a|departamento"),
        "administration": _words(r"\badministra[ct]i[oó]n\b|\badministração\b|\bamministrazione\b|amt\b|verwaltung\b"),
    },
    "bank_or_insurer_name": {
        "bank": _words(r"bank|banque|banc[oa]|bancari|credit|crédit|crédito|kredit|sparkasse|caja|caixa|cassa|savings|financ"),
        "insurer": _words(r"insur|assur|asegur|seguro|segurador|versicher|assicura|mutu|kasse\b|plano de saúde|prévoyance"),
        "health": _words(r"krankenkasse|pflegekasse|kranken|maladie|santé|salud|saúde|health|sanitaria|salute"),
        "pension": _words(r"pension|retraite|retirement|rente\b|previd|pensão|pensões|pensiones|pensione|vorsorge|leben|\blife\b|\bvie\b|\bvida\b|\bvita\b|sterbe"),
    },
    "medical_facility_name": {
        "hospital": _words(r"hospital|hôpital|krankenhaus|spital|klinikum|ospedal"),
        "clinic": _words(r"clinic|clinique|cl[ií]nica|klinik\b|casa di cura|polyclin|policl[ií]n"),
        "practice": _words(r"practice|cabinet|praxis|consultorio|consultório|consultation|studio medico|arzt|\bgp\b|physician|ambulatorio"),
        "centre": _words(r"medical cent|health cent|centro de salud|centro médico|centro sanitario|centro de atención|centro de saúde|centro medico|"
                         r"centre de santé|maison de santé|gesundheitszentrum|\bmvz\b|unidade de saúde|centre médical"),
        "health_authority": _words(r"azienda sanitaria|\basl\b"),
    },
    "school_or_university_name": {
        "school": _words(r"school|(?<!hoch)schule|école|ecole|escuela|escola|scuola|scolaire|scolastic|collège|lycée|liceo|colegio|colégio|instituto|istituto|\bies\b|"
                         r"\bceip\b|gymnasium|asilo|infanzia|jardim de infância|academy"),
        "higher": _words(r"universit|universi[dt]ad|hochschule|ateneo|college|faculdade|cégep|ensino superior|polit[eé]cnic|tecnológico|institute of technology"),
        "cegep": _words(r"cégep"),  # Quebec only
        "primary_es": _words(r"\bceip\b|colegio|escuela"),  # Spanish: a colegio or an escuela is no instituto
        "secondary_es": _words(r"\bies\b|instituto"),
    },
    "association_or_club_name": {
        "sport": _words(r"sport|deport|athlet|atlét|football|fútbol|futebol|calcio|rowing|tennis|sailing|soccer|rugby|basket|handball|pallavolo|\bfc\b|\bsv\b|"
                        r"\btsv\b|\btv\b|\ba\.?s\.?d\b|turn|náutico|golf|swim|natación|cycl|cicl|running|hockey|volley|judo|karate"),
        "club": _words(r"\bclub|clube|circolo|círculo"),
        "association": _words(r"associ|asoci|society|amicale|verein|e\. ?v\.|coletividade|grupo|comité|union|peña|(?<=[a-zäöü])club\b|"
                              r"\b(?:fc|sv|sc|tsv|tv|asv|vfb|vfl)\b"),  # a German sports club is a Verein
        "foundation": _words(r"foundation|fondation|fundación|stiftung|fondazione|fundação"),
    },
    "religious_community_name": {
        "church": _words(r"church|parish|église|paroisse|iglesia|parroqui|kirch|pfarr|chiesa|parrocchi|igreja|paróquia|cathedral|catedral|chapel"),
        "parish": _words(r"parish|paroisse|parroqui|pfarr|parrocchi|paróquia"),
        "diocese": _words(r"diocesi|diócesis|diocese|bistum"),
        "mosque": _words(r"mosque|mosquée|mezquita|moschee|moschea|mesquita|masjid|islam|musulm|muslim"),
        "synagogue": _words(r"synagog|sinagog|jewish|juive|israelit|jüdisch|ebraic|judaic|judía"),
    },
    "professional_firm_name": {
        "law": _words(r"\blaw\b|lawyer|attorney|solicitor|legal|avocat|abogad|jur[ií]dic|rechtsanw|anwalt|avvocat|\bavv\.|advocacia|advogad|bufete|"
                      r"derecho|\bdroit|diritto|direito"),
        "notary": _words(r"nota[ir]|notár|notar|cartório|tabelionato|\bétude\b"),
        "accountancy": _words(r"account|comptab|contab|contador|commercialista|steuer|wirtschaftspr|gestor[ií]a|treuhand|fiduciaire|audit|revisor|bookkeep|"
                              r"\bcpas?\b|\btax|fiscal|tribut|asesor|payroll|patrimoine|consult(?!orio|ório)|impuesto|imposto|impôt|finan[zc]"),
        "pharmacy": _words(r"pharm|farm[aá]c|apothek|drug ?store|chemist|botica"),
        "medical": _words(r"praxis|cl[ií]ni|studio medico|physio|fisio|dental|dentaire|dentist|zahn|optic|óptica|ottica|opticien|médic|medic|therap|kiné|"
                          r"krankengymn|podolog|psicolog|riabilit|ortoped|salud|saúde|santé|health|family practice|consultorio|consultório|ambulatorio"),
        "technical": _words(r"ingenier|arquitect|architekt|architett|ingegn|engineer|architect|geometra|engenh|\bing\."),
        "animal": _words(r"veterin|vétérin|animal|\btier|\bpet\b"),
    },
}
# entity type -> stratum of its list -> the kinds of a name that shows no kind word ("Emberton Trust Company" among the banks). No kind where the
# stratum mixes kinds: such a name stands only under a label that names no kind.
STRATUM_KINDS = {
    "care_or_custody_facility_name": {"care": frozenset(), "custody": frozenset()},
    "public_body_name": {"justice_police": frozenset(), "administration": frozenset({"administration"})},
    "bank_or_insurer_name": {"banks": frozenset({"bank"}), "insurers": frozenset({"insurer"})},
    "medical_facility_name": {"hospitals": frozenset(), "practices": frozenset()},
    "school_or_university_name": {"schools": frozenset({"school"}), "higher": frozenset({"higher"})},
    "association_or_club_name": {"sport": frozenset({"sport"}), "civic": frozenset({"association"})},
    "religious_community_name": {"christian": frozenset({"church"}), "other": frozenset()},
    "professional_firm_name": {"legal_office": frozenset({"law"}), "health_shop": frozenset()},
}
# The document types about a vehicle, a home or a journey, and the kinds of insurer that such a document does not name: a car accident
# statement and a home policy name no pension fund, no life insurer and no health insurance fund (dry run and sheet reading of round 3:
# "Pensionskasse Murtental" as the insurer of driver A, a health plan on an accident statement).
THING_DOCUMENTS = re.compile(r"^(?:automotive|real_estate|travel|logistics)_|accident_statement|insurance_policy_schedule|adjuster_report")
PERSON_INSURERS = frozenset({"health", "pension"})
# A label of professional_firm_name that names an office and no profession ("Cabinet", "Kanzlei", "Firm name") carries the firms of the
# professions that use the word: the first row that fits.
OFFICE_LABELS = (
    (_words(r"cabinet|studio\b|practice"), frozenset({"law", "notary", "accountancy", "medical", "technical", "animal"})),
    (_words(r"kanzlei"), frozenset({"law", "notary", "accountancy"})),
    (_words(r"despacho|escritório|\bfirm|gabinete|estudio\b|sociedade"), frozenset({"law", "accountancy", "technical"})),
)
# The field label of a region: country -> stratum of the list (names, further_names) -> labels. The first level has another name in each
# country (State: Ohio, Région : Bretagne, Kanton: Uri, Comunidad autónoma: Galicia), so the labels of the language list do not fit. The list
# holds the first level and the larger areas only (decision S05): the label of a unit below it (County, Département, Provincia in Spain) is a
# label of DISTRICT_LABELS.
_STATE, _PROVINCE, _COMMUNITY = ("State",), ("Province", "Province/Territory"), ("Comunidad autónoma", "Comunidad o ciudad autónoma")
_AUTONOMOUS_CITY = ("Ciudad autónoma", "Comunidad o ciudad autónoma")
REGION_LABELS = {
    "US": {"names": _STATE, "further_names": _STATE},
    "GB": {"further_names": ("Nation", "Region")},  # England, Scotland, Wales, Northern Ireland
    "IE": {"further_names": ("Province",)},
    "AU": {"names": ("State", "State/Territory")},
    "CA": {"names": _PROVINCE},
    "FR": {"names": ("Région",), "further_names": ("Région",)},
    "BE": {"names": ("Région",)},
    "CH_FR": {"names": ("Canton",)},
    "QC": {"names": ("Province",)},
    "ES": {"names": _COMMUNITY, "further_names": _COMMUNITY},
    "MX": {"names": ("Estado", "Entidad federativa"), "further_names": ("Región", "Zona")},
    "AR": {"names": ("Provincia",), "further_names": ("Región",)},
    "CO": {"names": ("Departamento",)},
    "DE": {"names": ("Bundesland",)},
    "AT": {"names": ("Bundesland",)},
    "CH_DE": {"names": ("Kanton",)},
    "IT": {"names": ("Regione",)},
    "PT": {"names": ("Distrito", "Distrito/Região Autónoma"), "further_names": ("Região",)},
    "BR": {"names": ("Estado",), "further_names": ("Região",)},
}
# The labels of a first-level unit that is no unit of the main level of its country: an autonomous city of Spain is no community
# ("Comunidad autónoma: Melilla" stood in the draws of the review of wave 3).
REGION_LABELS_OF_NAME = {"ES": {"Ceuta": _AUTONOMOUS_CITY, "Melilla": _AUTONOMOUS_CITY}}
# The field label of the letter code of a first-level region, in the countries whose forms write such codes (the list of CODE_TYPE, stratum
# "codes"). Not Italy: "Provincia" and "Prov." are labels of the name of a province only (DISTRICT_LABELS, class LOCATION), and the makers
# of this module make no province code under them. The code of a province in the region slot of an address has the class of the slot,
# REGION_OR_COUNTRY (item S12 of batch 5; makers/contact.py makes it).
REGION_CODE_LABELS = {
    "US": ("State", "ST"), "AU": ("State", "State/Territory"), "CA": _PROVINCE, "CH_FR": ("Canton", "Ct."), "MX": ("Estado", "Entidad federativa"),
    "AT": ("Land",), "CH_DE": ("Kanton", "Kt."), "BR": ("Estado", "UF"),
}
# The field label of a school class: each school system has its own word (Grade: 7th grade, Year group: Year 4, Série: 5ª série).
SCHOOL_LABELS = {
    "US": ("Grade", "Grade level"), "GB": ("Year group", "Year", "Class"), "IE": ("Class", "Year"), "AU": ("Year level", "Year", "Grade"),
    "CA": ("Grade", "Grade level"), "FR": ("Classe", "Niveau scolaire", "Niveau"), "BE": ("Classe", "Année d'études", "Niveau"),
    "CH_FR": ("Classe", "Degré", "Niveau"), "QC": ("Niveau scolaire", "Année", "Classe"), "ES": ("Curso", "Nivel educativo"),
    "MX": ("Grado", "Grado escolar"), "AR": ("Curso", "Grado/Año"), "CO": ("Grado", "Curso"), "DE": ("Klasse", "Klassenstufe", "Jahrgangsstufe"),
    "AT": ("Klasse", "Schulstufe"), "CH_DE": ("Klasse", "Klassenstufe"), "IT": ("Classe", "Classe frequentata"), "PT": ("Ano de escolaridade", "Ano"),
    "BR": ("Série", "Ano", "Série/Ano"),
}
COUNTRY_LABELS = {
    "region_or_state": lambda country, entry: REGION_LABELS_OF_NAME.get(country, {}).get(entry.value) or REGION_LABELS[country][entry.stratum],
    "school_class_or_year": lambda country, entry: SCHOOL_LABELS[country],
}
# The same fields in English, for the keys of a file of another language with English keys: a word that fits the level of every country.
ENGLISH_COUNTRY_LABELS = {"region_or_state": ("Region", "region"), "school_class_or_year": ("School year", "Class", "school_year")}
# The field label of a district: country -> level -> labels. "region level" is the unit below the first level that a form of the country names
# as the region of a home (common.Area.region where the list of region_or_state does not hold it: a county of England, a département, a province
# of Spain), "county" the unit between the town and the region (common.Area.county), "quarter" a part of the town (common.Home.quarter). A label
# names one level: "County: Headingley" is wrong. No label of a region level is a label of REGION_LABELS of its country: the label shows the class.
REGION_LEVEL, COUNTY, QUARTER = "region level", "county", "quarter"
DISTRICT_LABELS = {
    "US": {COUNTY: ("County",), QUARTER: ("Neighborhood", "District")},
    "GB": {REGION_LEVEL: ("County", "County or area"), COUNTY: ("County",), QUARTER: ("District", "Neighbourhood", "Area")},
    "IE": {REGION_LEVEL: ("County", "County or area"), COUNTY: ("County",), QUARTER: ("District", "Neighbourhood", "Area")},
    "AU": {COUNTY: ("Local government area", "LGA", "Council area"), QUARTER: ("Suburb",)},
    "CA": {COUNTY: ("County", "County or region"), QUARTER: ("Neighbourhood", "District")},
    "FR": {REGION_LEVEL: ("Département",), COUNTY: ("Arrondissement",), QUARTER: ("Quartier", "Secteur")},
    "BE": {REGION_LEVEL: ("Province",), COUNTY: ("Arrondissement",), QUARTER: ("Quartier", "Section")},
    "CH_FR": {COUNTY: ("District",), QUARTER: ("Quartier",)},
    "QC": {REGION_LEVEL: ("Région administrative", "Région"), COUNTY: ("MRC",), QUARTER: ("Quartier", "Arrondissement", "Secteur")},
    "ES": {REGION_LEVEL: ("Provincia",), COUNTY: ("Comarca",), QUARTER: ("Barrio", "Distrito", "Zona")},
    "MX": {COUNTY: ("Municipio", "Alcaldía o municipio"), QUARTER: ("Colonia", "Col.", "Fraccionamiento")},
    # not the bare "Partido": it is the label of a political party in the Spanish lists (one label, two classes)
    "AR": {COUNTY: ("Departamento", "Partido o departamento"), QUARTER: ("Barrio",)},
    "CO": {COUNTY: ("Provincia",), QUARTER: ("Barrio", "Localidad", "Comuna")},
    "DE": {REGION_LEVEL: ("Region", "Regierungsbezirk oder Region"), COUNTY: ("Landkreis", "Kreis"), QUARTER: ("Stadtteil", "Ortsteil", "Stadtbezirk")},
    "AT": {COUNTY: ("Bezirk", "Politischer Bezirk"), QUARTER: ("Stadtbezirk", "Ortsteil", "Gemeindebezirk")},
    "CH_DE": {COUNTY: ("Bezirk", "Amtsbezirk"), QUARTER: ("Quartier", "Stadtkreis", "Stadtteil")},
    "IT": {COUNTY: ("Provincia",), QUARTER: ("Quartiere", "Zona", "Rione")},
    "PT": {QUARTER: ("Freguesia", "Bairro")},  # the distrito is the first level: the list of region_or_state holds it
    "BR": {COUNTY: ("Município",), QUARTER: ("Bairro", "Bairro de residência")},
}
# For the keys of a file of another language with English keys. "Region" is the English key of a first-level region (ENGLISH_COUNTRY_LABELS).
ENGLISH_DISTRICT_LABELS = {REGION_LEVEL: ("County", "county"), COUNTY: ("District", "district"), QUARTER: ("Neighbourhood", "neighbourhood")}
# The weights of the levels of a district among the levels that a home has: a form names the département or the county of a home more often
# than its arrondissement or its quarter.
DISTRICT_WEIGHTS = {REGION_LEVEL: 2, COUNTY: 1, QUARTER: 1}
# The level of the example of the taxonomy format that names a country: a district of the other level has the name of its level as format.
DISTRICT_FORMAT_LEVELS = {"US": COUNTY, "DE": QUARTER, "MX": QUARTER, "BR": QUARTER, "PT": QUARTER, "FR": QUARTER}
# What stands between the head word of a district and its name ("arrondissement de Lille", "district de la Sarine"), the longest first. Under a
# field label that is the head word the name stands alone ("Arrondissement: Lille").
HEAD_WORD_LINKS = ("de la ", "de los ", "de las ", "de l'", "del ", "des ", "dos ", "das ", "du ", "de ", "di ", "do ", "da ", "d'", "of ")
# An Italian link that holds the article of the name: "provincia dell'Aquila" is the province of L'Aquila, "provincia della Spezia" of La Spezia.
ITALIAN_ARTICLE_LINKS = {"dell'": "L'", "della ": "La ", "dello ": "Lo ", "delle ": "Le ", "degli ": "Gli ", "dei ": "I "}
# country -> phrases that say where the person lives. "{v}" is the name of the country (common.COUNTRY_NAMES).
RESIDENCE_PHRASES = {
    "US": ("lives in the {v}", "resident of the {v}"), "GB": ("lives in the {v}", "resident in the {v}"), "IE": ("lives in {v}", "resident in {v}"),
    "AU": ("lives in {v}", "resident in {v}"), "CA": ("lives in {v}", "resident in {v}"), "FR": ("réside en {v}", "vit en {v}"),
    "BE": ("réside en {v}", "vit en {v}"), "CH_FR": ("réside en {v}", "vit en {v}"), "QC": ("réside au {v}", "vit au {v}"),
    "ES": ("reside en {v}", "vive en {v}"), "MX": ("reside en {v}", "vive en {v}"), "AR": ("reside en {v}", "vive en {v}"),
    "CO": ("reside en {v}", "vive en {v}"), "DE": ("wohnhaft in {v}", "lebt in {v}"), "AT": ("wohnhaft in {v}", "lebt in {v}"),
    "CH_DE": ("wohnhaft in der {v}", "lebt in der {v}"), "IT": ("residente in {v}", "vive in {v}"), "PT": ("residente em {v}", "vive em {v}"),
    "BR": ("residente no {v}", "mora no {v}"),
}
# A phrase of the country list that speaks of a stay or a journey: only such a phrase names another country than the home of the person.
VISIT_PHRASE = re.compile(r"stay|travel|trip|visit|holiday|vacation|séjourn|voyag|vacances|viaj|vacaciones|estancia|reist|urlaub|besuch|viaggi|vacanz|soggiorn|férias|estadia",
                          re.IGNORECASE)
# A phrase of the region list that says where the person comes from, was born or moved from ("moved here from [Virginia]", "stammt aus [Hamburg]"):
# the region of a person is the region of the home, and such a phrase names another place. A region stands only in a phrase without these words.
ELSEWHERE_PHRASE = re.compile(
    r"\b(?:from|moved|moving|came|comes|arrived|left|fled|born|native|n[ée]e?s?|venue?s?|arrivée?s?|zog|gezogen|kam|kommt|geboren|gebürtig|stammt|mud[oó]|vino|llegó|"
    r"nacid[oa]|natural|venut[oa]|nat[oa]|veio|vind[oa]|chegou|mudou|nascid[oa]|proveniente|procedente)\b|"
    r"\b(?:déménag|quitt|relocat|emigr|émigr|immigr|inmigr|originari|originaire|oriund|trasferit)", re.IGNORECASE)
# Where only the region takes an article, the article before the name shows the level: "au [Québec]" is the province, "à Québec" the town.
REGION_ARTICLES = {"QC": ("au ", "du ")}
COUNTRY_NAME, FILE_COUNTRY_CODE = "name", "two letters in a file syntax"  # the formats of country
OTHER_COUNTRY_SHARE = 0.35  # of the country values in running text: another country, in a phrase about a stay or a journey
# Files whose syntax holds the country as the two letters of ISO 3166: the element Ctry of an ISO 20022 file (read in round 4: <Ctry>Schweiz).
TWO_LETTER_COUNTRY_FILES = frozenset({"banking_iso20022_file"})
# The letter code of a region or of a country under a field label (decision S05): its own entity type, with the class REGION_OR_COUNTRY.
CODE_TYPE = "region_or_country_code_in_address_field"
REGION_CODE, ISO_CODE = "code of the region", "ISO code in a form"  # what a code names; the second is also the format of the code of a country
ISO_CODE_SHARE = 0.3  # of the codes of a home whose region has a letter code: the code of the country
POSTCODE_SHAPE = common.POSTCODE_SHAPE  # wide_pools.py reads it from this module
POSTCODE_PREFIX = {"BE": ("B-", 0.15), "CH_FR": ("CH-", 0.15), "CH_DE": ("CH-", 0.15), "DE": ("D-", 0.1), "AT": ("A-", 0.1)}  # country -> (prefix, share)
POSTAL_CODE_TYPES = tuple(entity_type.id for entity_type in taxonomy.ENTITY_TYPES if entity_type.label_class == "POSTAL_CODE" and entity_type.source == "pool")
# The entity types whose value is a part of the home of a person (common.home): the members of one household share them.
HOME_TYPES = ("postal_address_full", "street_address_line", "address_unit", "address_structured_syntax", "city", "district_or_county", "region_or_state",
              *POSTAL_CODE_TYPES)
HOUSEHOLD_TYPES = (*HOME_TYPES, "wifi_ssid")  # what the members of one household share: the home and its network
NUMBER_FIRST = {"US", "CA", "AU", "GB", "IE", "FR", "QC"}  # the house number stands before the street; Belgium and Switzerland write it after
ENGLISH_ADDRESS = ("US", "CA", "AU", "GB", "IE")
TOWN_LINES = ("{city} {postcode}", "{city}, {postcode}")  # the ways to write town and postal code in English, where no region stands between them
# The forms of a full address without its postal code (decision D40 P1, the kinds of pii_trace): street and town in one string, in English also
# with the unit first, as "unit/number", after an abbreviated street, or with middle dots between the parts. The names are the descriptions of
# the taxonomy formats.
STREET_AND_TOWN = "street and town without postal code"
UNIT_FIRST = "unit first, without postal code (US, GB, IE, AU, CA)"
UNIT_SLASH = "unit and number with a slash, without postal code (US, GB, IE, AU, CA)"
UNIT_AFTER = "unit after an abbreviated street, without postal code (US, GB, IE, AU, CA)"
MIDDLE_DOTS = "parts between middle dots, without postal code (US, GB, IE, AU, CA)"
UNIT_FORMS = (UNIT_FIRST, UNIT_SLASH, UNIT_AFTER, MIDDLE_DOTS)
# language -> the share of the full addresses of a home with street and number that have one of these forms; OTHER_TOWN_FORM_SHARE for the other
# languages. A plan of 30,000 sheets holds 456 to 585 full addresses per language (measured on data/synth/wide_plan_5000): the shares give
# about 300 such strings in English and 60 in each other language.
TOWN_FORM_SHARE, OTHER_TOWN_FORM_SHARE = {"en": 0.52}, 0.13
PARTS_OF_A_FULL_ADDRESS = ("city", "street_address_line", "address_unit")  # beside one of them a full address has the layout of the country
STREET_ABBREVIATIONS = {"Street": "St", "Road": "Rd", "Avenue": "Ave", "Lane": "Ln", "Drive": "Dr", "Boulevard": "Blvd", "Court": "Ct", "Square": "Sq",
                        "Terrace": "Ter", "Place": "Pl", "Crescent": "Cres", "Highway": "Hwy", "Parade": "Pde", "Circle": "Cir", "Close": "Cl"}
STATE_IN_TOWN_LINE = ("with the state", "without the state")  # Mexico and Colombia
OLD_ARGENTINE_CODE = "old 4-digit form"
INTERSECTIONS = {"en": ("corner of {a} and {b}",), "es": ("{a} esq. {b}", "{a} esquina {b}"), "de": ("Ecke {a}/{b}",)}  # no article needed
FRENCH_CONTRACTING_ARTICLES = ("Le ", "Les ")  # "né à Le Havre" is wrong: these towns get the field form
CITY_ARTICLES = ("Le ", "La ", "Les ", "L'", "El ", "Los ", "Las ")
CERTAINTY_LETTERS = "GVAZ"  # German sick note: gesichert, Verdacht, ausgeschlossen, Zustand nach
DEPENDANTS_SHARE = 0.35  # of family_composition values: a number of dependent children
OTHER_GENDER_SHARE = 0.1  # of the persons: gender_or_sex is an entry that fits every person (non-binary, X, other), not the sex of the person
MOTHER_SHARE = 0.15  # of person_former_name values: the maiden name of the mother
MIDDLE_INITIAL_SHARE = 0.12  # of the full names in English: "Tessa J. Morgan"
INITIAL_ONLY_SHARE = 0.4  # of the middle names on a field or cell layout: the initial alone
UPPER_CASE_SHARE = 0.15  # of the surnames
# The bank messages whose name lines are written in capitals without accents (decision D40 B3: a name in capitals is PERSON_NAME or
# ORGANIZATION; review of wave 2: 13 of 14 company, bank and family names of these files stood in mixed case).
BANK_MESSAGES = frozenset({"banking_swift_mt103", "banking_mt940_statement", "banking_bai2_file"})
ZIP_PLUS_4_SHARE = 0.15
NO_HYPHEN_SHARE = 0.2  # of the Brazilian postal codes
CERTAINTY_LETTER_SHARE = 0.3  # of the diagnosis codes of a German document
LEGAL_FORMS = frozenset({  # a company name with one of these words has a legal form
    "SA", "S.A.", "SARL", "SAS", "S.A.S.", "SCA", "SNC", "S.L.", "SL", "S.L.U.", "S.A.U.", "GmbH", "AG", "KG", "OHG", "UG", "SE", "S.p.A.", "SpA", "S.r.l.", "Srl",
    "SRL", "S.n.c.", "S.a.s.", "Ltda", "Ltda.", "Lda", "Lda.", "Inc", "Inc.", "Ltd", "Ltd.", "LLC", "PLC", "plc", "Pty", "Corp", "Corp.", "C.V.", "Sàrl", "Limited",
    "SCRL", "SPRL", "BV", "NV", "EIRELI", "S/A",
})
# Wi-Fi names with a name of the person: "{f}" the family name, "{g}" the given name, "{d}" a device. A sign stands between the name and the
# rest, so that each piece has a boundary.
WIFI_FAMILY = {
    "en": ("{f}-WiFi", "{f}_Home", "{f}-5G", "{f}_Guest"), "fr": ("Famille-{f}", "Wifi-{f}", "{f}_Maison", "Chez-{f}"),
    "es": ("Casa-{f}", "Familia-{f}", "WiFi-{f}", "{f}_Casa"), "de": ("WLAN-{f}", "Familie-{f}", "{f}-WLAN", "{f}_Gast"),
    "it": ("Casa-{f}", "Famiglia-{f}", "WiFi-{f}", "{f}_Casa"), "pt": ("Casa-{f}", "Familia-{f}", "WiFi-{f}", "{f}_Casa"),
}
WIFI_HOTSPOT = {"en": "{g}'s {d}", "fr": "{d} de {g}", "es": "{d} de {g}", "de": "{d} von {g}", "it": "{d} di {g}", "pt": "{d} de {g}"}
HOTSPOT_DEVICES = ("iPhone", "iPhone", "Galaxy S24", "Galaxy A55", "Pixel 8", "Redmi Note 13", "moto g54")
WIFI_FAMILY_SHARE, WIFI_HOTSPOT_SHARE = 0.15, 0.15
WIFI_WITH_FAMILY, WIFI_HOTSPOT_FORMAT, ROUTER_DEFAULT = "with a family name", "phone hotspot", "router default"
SSID_ALPHABETS = {"{d}": string.digits, "{h}": "0123456789ABCDEF", "{a}": string.ascii_uppercase}

# Entity types whose list holds entries with carriers and that need no other rule.
LISTED_PLACED_TYPES = (
    "region_or_state", "security_question_answer", "gender_or_sex", "gender_identity", "nationality_or_citizenship", "immigration_status",
    "ethnic_origin", "ethnicity_census_category", "language_spoken", "religion_or_belief", "political_party_membership", "trade_union_membership",
    "sexual_orientation_term", "diagnosis_or_condition", "disability_or_impairment", "mental_health_condition", "pregnancy_or_reproductive_status",
    "allergy_or_intolerance", "genetic_finding", "vaccination_status", "cause_of_death", "medication_name", "procedure_or_surgery",
    "therapy_or_care_service", "medical_device_or_implant", "offence_or_charge", "marital_status", "legal_capacity_status", "occupation_or_job_title",
    "employment_status", "security_clearance_or_military_status", "degree_or_qualification", "school_class_or_year", "benefit_received",
    "payment_default_status",
    # label space v2 (decision D41.6): the kinds that the writer alone writes rarely
    "tobacco_use", "alcohol_use", "drug_use", "substance_use_treatment", "addiction_or_dependence", "psychotherapy_or_psychiatric_care",
    "self_harm_or_suicidality", "gene_variant_hgvs", "karyotype", "carrier_or_predisposition_status", "kinship_test_result",
    "sick_leave_or_work_incapacity", "disability_degree_or_care_level", "administrative_health_status", "special_needs_plan_or_accommodation",
    "sti_or_hiv_status", "abortion_or_miscarriage", "contraception_or_fertility_treatment", "gender_affirming_care", "care_directive_or_donor_status",
    # wave 3: the closed list of the areas larger than a country (decision S05)
    "supranational_area",
    # wave 3 (M05, S09): the kinds of CRIMINAL_RECORD that are no charge and no conviction
    "administrative_sanction_or_proceeding", "security_or_supervision_measure", "suspicion_or_watchlist_flag", "traffic_offence_or_driving_ban",
    "crime_victim_status", "protected_witness_or_informant_status",
)
# Entity types whose list holds names that are their own text.
LISTED_NAME_TYPES = (
    "public_body_name", "medical_facility_name", "school_or_university_name", "bank_or_insurer_name", "association_or_club_name",
    "religious_community_name", "care_or_custody_facility_name",
)
# A status or a name that a person has once: the entry is drawn by a generator seeded by the person.
ONCE_TYPES = frozenset({
    "person_alias_nickname", "gender_or_sex", "gender_identity", "nationality_or_citizenship", "immigration_status", "ethnic_origin",
    "ethnicity_census_category", "religion_or_belief", "sexual_orientation_term", "marital_status", "legal_capacity_status", "employment_status",
    "school_class_or_year", "cause_of_death", "protected_witness_or_informant_status",
})
# The ends of the labelled piece of a list entry of an annotated class (item S11 of batch 5). The piece is the term with its own adjectives and
# complements, as the find prompt of the annotator pass asks, so that the sheet spans and the annotator spans of one class have the same ends.
# A verb, an answer word and the negation word of a denied fact stand outside the piece: "inyecta [heroína]", "Yes, [Torres Strait Islander]",
# "sem [vacinas]", "no [convictions]". Language -> the negation words (lower case), and language -> the words that no piece starts with: the
# verbs, the answer words and the negation words (a word ends at a space, a comma or an apostrophe, so "non-smoker" and "no-fly list" are one
# word and stay).
NEGATION_WORDS = {
    "en": frozenset({"no", "not", "never", "without"}),
    "fr": frozenset({"non", "sans", "aucun", "aucune", "pas", "ne", "n", "jamais"}),
    "es": frozenset({"no", "sin", "ningún", "ninguna", "ninguno", "nunca"}),
    "de": frozenset({"nicht", "kein", "keine", "keinen", "keiner", "keinem", "ohne", "nie"}),
    "it": frozenset({"no", "non", "senza", "nessun", "nessuna", "nessuno", "mai"}),
    "pt": frozenset({"não", "sem", "nenhum", "nenhuma", "nunca"}),
}
OUTSIDE_FIRST_WORDS = {language: frozenset(words) | NEGATION_WORDS[language] for language, words in {
    "en": {"chew", "chews", "cut", "drinks", "gave", "has", "have", "inject", "injected", "injects", "lacks", "lost", "misuses", "mixes", "needs",
           "quit", "requires", "smoke", "smoked", "smokes", "snorted", "snorts", "stopped", "takes", "uses", "vapes", "yes"},
    "fr": {"boit", "consomme", "fume", "marche", "nécessite", "prend", "souffre", "utilise", "vit", "oui"},
    "es": {"aprobó", "bebe", "consuma", "consume", "dejó", "esnifa", "fuma", "fumaba", "inhala", "inyecta", "necesita", "padece", "perdí", "prestó",
           "requiere", "sabe", "sufre", "tiene", "toma", "usa", "utiliza", "sí"},
    "de": {"benötigt", "braucht", "hat", "konsumiert", "leidet", "nimmt", "nutzt", "raucht", "trinkt", "ja", "nein"},
    "it": {"allatta", "assume", "cammina", "consuma", "deambula", "fuma", "ha", "inietta", "necessita", "si", "sniffa", "soffre", "usa", "utilizza",
           "vive", "sì"},
    "pt": {"aguarda", "bebe", "cheira", "consome", "cumpriu", "deixou", "fuma", "inala", "injeta", "necessita", "perdeu", "sabe", "sofre", "tem",
           "toma", "tomou", "usa", "use", "utiliza", "vive", "sim"},
}.items()}
# A status that is one term keeps its first word (the non-smoker and the person without work in two words, a directive by its name, a category
# of a census form, a driving licence with no points left: "sin puntos" states a traffic fact and denies none): language -> the terms, in lower
# case. A piece that is such a term, or that goes on after it, is whole.
WHOLE_STATUS_TERMS = {
    "en": ("no religion", "no children", "no dependants", "no formal qualifications", "no recourse to public funds", "never married", "never smoked",
           "not vaccinated", "not hispanic or latino", "not a visible minority", "not for resuscitation", "without status", "smoke inhalation",
           "quit smoking programme", "has capacity", "have capacity", "lacks capacity", "lacks decision-making capacity"),
    "fr": ("ne pas réanimer", "non réanimation", "aucun diplôme", "sans diplôme", "non ambulatoire", "non verbal", "non verbale", "sans emploi",
           "sans profession", "sans charge de famille", "sans enfant", "non binaire", "sans religion", "jamais fumé", "non fumeur", "non fumeuse",
           "non vacciné", "non vaccinée"),
    "es": ("no apta", "no apto", "no bebedor", "no bebedora", "no intubar", "no reanimación", "no reanimar", "no resucitar", "sin estudios", "no verbal",
           "sin autonomía para desplazarse", "sin empleo", "sin trabajo", "sin cargas familiares", "sin hijos", "no binaria", "no binario",
           "sin papeles", "no creyente", "sin religión", "no fumador", "no fumadora", "nunca ha fumado", "no vacunada", "no vacunado", "sin vacunar",
           "sabe leer y escribir", "sin puntos"),
    "de": ("nicht arbeitsfähig", "nicht dienstfähig", "nicht diensttauglich", "nicht fahrtauglich", "nicht geeignet", "nicht sporttauglich",
           "nicht tauglich", "nicht verwendungsfähig", "nicht reanimieren", "kein schulabschluss", "ohne berufsausbildung", "ohne schulabschluss",
           "nicht gehfähig", "nicht sprechend", "nicht stehfähig", "nicht erwerbstätig", "ohne kinder", "keine pronomen", "nicht eindeutiger gentest",
           "ohne papiere", "ohne bekenntnis", "ohne konfession", "nicht nachweisbare viruslast", "nicht nachweisbarer viruslast", "nie geraucht",
           "nicht geimpft", "nicht gegen grippe geimpft", "nicht gegen tollwut geimpft"),
    "it": ("non idonea", "non idoneo", "non rianimare", "nessun titolo di studio", "senza titolo di studio", "non autosufficiente", "non deambulante",
           "non udente", "non vedente", "non verbale", "senza carichi di famiglia", "senza figli", "non binaria", "non binario", "senza documenti",
           "senza permesso di soggiorno", "non credente", "senza religione", "non abile al lavoro", "mai fumato", "non fumatore", "non fumatrice",
           "non vaccinata", "non vaccinato"),
    "pt": ("não apta", "não apto", "não reanimar", "sem escolaridade", "sem qualificações", "não verbal", "sem emprego", "sem trabalho", "sem dependentes",
           "sem filhos", "não binária", "não binário", "sem religião", "não penalização", "nunca fumou", "não fumador", "não fumadora", "não fumante",
           "não vacinada", "não vacinado", "sabe ler e escrever", "sem pontos na carta"),
}
# A verb or a phrase of denial in the words before the span of a phrase ("denies [illicit drug use]", "kein Anhalt für [Harnwegsinfekt]", "nega
# [consumo de álcool]", "absence d'[idéation suicidaire]"): language -> the phrases as the carriers of the lists write them, in lower case and
# without punctuation ("absence d" is "absence d'"). Final step before the run of 30,000 sheets, item 7.
DENIAL_PHRASES = {
    "en": ("denies", "no evidence of", "no history of", "no sign of", "no signs of", "ruled out", "negative for", "clear of"),
    "fr": ("nie", "absence de", "absence d", "pas de signe de"),
    "es": ("niega", "descarta", "descartada", "descartado", "sin signos de"),
    "de": ("verneint", "bestreitet", "ausschluss", "frei von", "kein hinweis auf", "keine hinweise auf", "keine anzeichen", "kein anhalt für"),
    "it": ("nega", "negato", "negata", "esclude", "esclusa", "escluso", "assenza di"),
    "pt": ("nega", "descartada", "descartado"),
}
# What cuts a phrase of denial from the span: the term is then stated, not denied. After a word of cause a new clause starts and the span is
# the reason of the denied thing ("credito negato perché [segnalato in Experian]"). The word of means alone between the phrase and the span
# makes the span the proof of the denial ("se descarta con [HLA-B27 negativo]"); with more words between them the phrase still denies the
# span ("escluso un uso problematico con [dipendenza da cannabis]").
CAUSE_WORDS = {"en": ("because",), "fr": ("car", "parce"), "es": ("porque",), "de": ("weil",), "it": ("perché", "poiché"), "pt": ("porque",)}
MEANS_WORD = {"en": "with", "fr": "avec", "es": "con", "de": "mit", "it": "con", "pt": "com"}
_FIRST_WORD = re.compile(r"([^\W\d_]+)[ ,'’]")
_WORD = re.compile(r"[^\W\d_]+")
_CLAUSE_END = {lang: re.compile(rf"[,;:.]|(?<![^\W\d_])(?:{'|'.join(words)})(?![^\W\d_])") for lang, words in CAUSE_WORDS.items()}
_DENIAL = {lang: re.compile(rf" (?:{'|'.join(phrases)}) (?!{MEANS_WORD[lang]} $)") for lang, phrases in DENIAL_PHRASES.items()}
# The youngest age in years at which a person can have a value of an entity type. A younger person raises Unfit.
ADULT_LIFE = 16  # work, marriage, an own household, debts
TEENAGER = 14  # not a fact about a child: a contraception method for a boy of 8 makes a document that no one would write
HIGHER_EDUCATION = 17  # a university and a degree
SCHOOL_CHILD = 6  # the first age at which a form states a fact that the child did not choose and cannot say (a religion on a school form)
MIN_AGES = {
    "marital_status": ADULT_LIFE, "occupation_or_job_title": ADULT_LIFE, "employment_status": ADULT_LIFE, "degree_or_qualification": HIGHER_EDUCATION,
    "security_clearance_or_military_status": ADULT_LIFE, "trade_union_membership": ADULT_LIFE, "political_party_membership": ADULT_LIFE,
    "payment_default_status": ADULT_LIFE, "family_composition": ADULT_LIFE, "pregnancy_or_reproductive_status": TEENAGER, "sexual_orientation_term": TEENAGER,
    "legal_capacity_status": common.ADULT_AGE, "benefit_received": common.ADULT_AGE, "religion_or_belief": SCHOOL_CHILD,
    "care_or_custody_facility_name": common.ADULT_AGE,  # the list holds homes for old people and prisons for adults
    # label space v2: no record states the tobacco, alcohol or drug use of a child; a treatment, an addiction, a sick leave from work, a
    # fitness verdict and a result of a sexual-health test are facts of adult life; a directive and a self-help group are of an adult
    "tobacco_use": TEENAGER, "alcohol_use": TEENAGER, "drug_use": TEENAGER, "self_harm_or_suicidality": TEENAGER, "abortion_or_miscarriage": TEENAGER,
    "contraception_or_fertility_treatment": TEENAGER, "substance_use_treatment": ADULT_LIFE, "addiction_or_dependence": ADULT_LIFE,
    "sick_leave_or_work_incapacity": ADULT_LIFE, "administrative_health_status": ADULT_LIFE, "sti_or_hiv_status": ADULT_LIFE,
    "gender_affirming_care": ADULT_LIFE, "self_help_group_membership": common.ADULT_AGE, "care_directive_or_donor_status": common.ADULT_AGE,
    "psychotherapy_or_psychiatric_care": SCHOOL_CHILD, "religious_membership": SCHOOL_CHILD,
    # wave 3: a licence, a trade and a driving licence are of an adult; a protected witness and an informant are adults
    "administrative_sanction_or_proceeding": common.ADULT_AGE, "traffic_offence_or_driving_ban": common.ADULT_AGE,
    "protected_witness_or_informant_status": common.ADULT_AGE,
}
# The entity types of a measure or a suspicion of criminal law against a person: not under the age of criminal responsibility of the country.
CRIMINAL_LAW_TYPES = frozenset({"offence_or_charge", "security_or_supervision_measure", "suspicion_or_watchlist_flag"})
# entity type -> (the words of an entry in the six languages, the youngest age, the oldest age) of the persons who can have the entry; the first
# line that matches counts. A person retires in the fifties at the earliest, a pupil and an apprentice are young, the head of a school or a
# surgeon has years of work behind them ("retired" at 20 and a head teacher of 18 were made).
_LEARNING = r"apprenti|auszubild|azubi|\bintern\b|stagiaire|becari|praktikant|werkstudent|tirocinante|estagiári|aprendiz|trainee|junior|graduate"
# The words of a reproductive status, in the six languages. A pregnancy, a birth and what follows them are of a woman from 15 to 50; the
# menopause comes after 42; a method of contraception and a fertility treatment end in the early fifties. On the plan of round 3, 11 of 62
# such values stood with a man and 18 with a woman above 55 or a girl under 13.
_PREGNANCY = (r"pregnan|expecting|gravid|schwanger|enceinte|grossesse|embaraz|gestant|gestac|gestaz|gestat|incinta|\bg\dp\d|primigest|mult[ií]par|post[- ]?partum|"
              r"postpartal|postnatal|pós-parto|posparto|puerp[eé]r|wochenbett|\bparto|accouche|childbirth|labou?r\b|wehen|geburt|caesar|c[eé]s[aá]r|c-section|"
              r"kaiserschnitt|sectio|breast|allait|stillend|stillzeit|lacta|amament|allatta|miscarr|fausse couche|\babort|\bivg\b|\bive\b|interruzione|"
              r"eclamps|placenta|hyperemesis|hiperémesis|morning sickness|stillbirth|termination|matern|mutterschutz")  # a maternity leave is a health fact (D44.5)
_MENOPAUSE = r"menopaus|ménopaus|wechseljahr|klimakter|climat[eé]r|hormone replacement|hormonersatz|hormonal sustitutiva|hormonal substitutiva|\bths\b|\bhrt\b"
_BIRTH_CONTROL = (r"contrace|anticoncep|verhütung|pill|pilule|píldora|pillola|pílula|\biud\b|\bdiu\b|spirale|stérilet|fertil|fécond|fecund|\bivf\b|\bfiv\b|fivet|"
                  r"icsi|\biui\b|insemin|insémin|kinderwunsch|befrucht|egg freezing|eizell|óvul|ovodon|ovocyt|reproducción asistida|procréation|\bpma\b")
# entity type -> sex -> the words of an entry that only a person of that sex has. Some lists give such an entry to every person.
_OF_WOMEN = _words(_PREGNANCY + "|" + _MENOPAUSE + r"|ovar|ovár|ovul|óvul|eizell|egg freezing|ovocyt|ovodon|uter|utér|gebärmutter|hyster|hister|isterect|endometr|"
                   r"tubal|trompe|trompas|laqueadura|eileiter|\biud\b|\bdiu\b|stérilet|spirale|pill|pilule|píldora|pillola|pílula|anticoncep|contracepti|"
                   r"verhütung|pcos|\bsop\b|pco-")
_OF_MEN = _words(r"vasect|vasekt|vasetto|sperm|esperm|male factor|masculin[ae]|männlich")
_EVERY_ENTRY, _NO_ENTRY = re.compile(""), re.compile("(?!)")
ENTRY_SEXES = {
    "pregnancy_or_reproductive_status": {"F": _OF_WOMEN, "M": _OF_MEN},
    "contraception_or_fertility_treatment": {"F": _OF_WOMEN, "M": _OF_MEN},
    "abortion_or_miscarriage": {"F": _EVERY_ENTRY, "M": _NO_ENTRY},  # every entry of the list is a fact of a woman
}
ENTRY_AGES = {
    "pregnancy_or_reproductive_status": ((_words(_MENOPAUSE), 42, 130), (_words(_PREGNANCY), 15, 50), (_words(_BIRTH_CONTROL), 15, 52)),
    "abortion_or_miscarriage": ((_EVERY_ENTRY, 15, 50),),
    "contraception_or_fertility_treatment": ((_EVERY_ENTRY, 15, 52),),
    # a plan of a school is of a pupil or a student; an adjustment of a workplace is of a person with work
    "special_needs_plan_or_accommodation": (
        (_words(r"workplace|poste de travail|arbeitsplatz|puesto de trabajo|posto di lavoro|posto de trabalho|reasonable adjustment"), 16, 70),
        (_EVERY_ENTRY, 3, 25)),
    # a pension of old age from 60; pay for a birth for a parent of 18 to 50; the benefits of a child and of an orphan are not of an adult
    "benefit_received": ((common.OLD_AGE_PENSION, 60, 130), (_words(r"matern|mutterschaft|patern|elterngeld|nacimiento y cuidado|parental|paje\b"), 18, 50),
                         (_words(r"orphan|orfandad|waisenrente|orphelin|orfan|órfã"), 0, 25)),
    # a status of a child (a minor, a ward, emancipated) is not the status of an adult; the type itself is made from 18 years (MIN_AGES)
    "legal_capacity_status": ((_words(r"minor|menor|minderjährig|mineur|minore|\bchild|looked after|in care\b|care order|supervision order|mündel|waise|"
                                      r"acogimiento|desamparo|emancip|émancip|patria potestad|pupille|affidamento|adoptab|adottab"), 0, 17),),
    "employment_status": (
        (_words(r"early retired|semi-retired|préretrait|prejubilad|frührentner|pensione anticipata"), 50, 70), (common.RETIRED, 58, 130),
        (_words(r"lycéen|schüler"), 14, 20), (_words(r"student|étudiant|estudiante|estudante|" + _LEARNING), 16, 30),
        (_words(r"matern|mutterschutz|patern|parental|elternzeit"), 18, 50),
    ),
    "occupation_or_job_title": (
        (_words(_LEARNING), 16, 35),
        (_words(r"\bhead|chief|director|directeur|directrice|direttore|direttrice|diretor|leiter|principal|\bceo\b|\bcfo\b|\bmd\b|\bvp\b|chair|président|"
                r"presidente|präsident|geschäftsführ|chefarzt|chefärzt|oberarzt|oberärzt|senior|manager|gerente|responsable|responsabile|\bjef[ea]\b|"
                r"\bcapo\b|\bchefe\b|professor|\bjudge|\bjuge\b|\bjuez|richter|giudice|\bjuiz|notar|notai|surgeon|chirurg|cirujan|cirurgi|consultant|"
                r"partner|captain|capitaine|kapitän|sergeant|inspector|inspecteur|kommissar|foreman|supervisor"), 30, 130),
        (_words(r"doctor|physician|practitioner|médecin|\barzt|ärztin|médic[oa]|\bmedico|dentist|zahn|lawyer|solicitor|barrister|avocat|abogad|anwalt|"
                r"anwältin|avvocat|advogad|pharmac|apothek|farmac[eê]utic|psycholog|psicólog|psicolog|psychiat|psiquiatr|psichiatr|architect|architekt|"
                r"arquitect|architett|engineer|ingénieur|ingenier|ingegner|engenheir|accountant|steuerberat|teacher|enseignant|professeur|profesor|"
                r"lehrer|insegnante|lecturer|scientist|chercheu|forscher|investigador|ricercat|pesquisador|veterin|vétérin|\bpilot|anaesthet|paediatric|"
                r"institut(?:eur|rice)|maestr[oa]|docente|procurador|\bfiscal\b|magistrat|logop|orthophon|nutricion|journalist|periodista|giornalist|jornalista"),
         24, 130),
    ),
    # the status of a child stands with a child; a student, an au pair and a working holiday maker are young ("menor não acompanhado" was made for an adult)
    "immigration_status": (
        (_words(r"minor|mineur|menor|minderjährig|minore|\bchild|kindernachzug"), 0, 17),
        (_words(r"student|étudiant|estudiante|estudante|au pair|working holiday|vacances-travail"), 17, 35),
    ),
}
# A tobacco value with a number of years or of pack-years ("smoker for 20 years", "40 pack-years", "30 paquets-année", "seit 15 Jahren
# Raucher"): the person has smoked that long since the age of TEENAGER at the earliest (review of wave 2: "heavy smoker with 40 pack-years"
# for a person of 17).
SMOKING_YEARS = re.compile(r"(\d+)[ -]?(?:pack[- ]?years?|py\b|years?\b|ans?\b|pa\b|paquets?[- ]ann[ée]es?|años?\b|paquetes?[- /]año|jahre|packungsjahre|pj\b"
                           r"|anni\b|pacchetti[- /]anno|anos?\b|maços[- /]ano|upa\b)", re.IGNORECASE)
HIGHER_STRATUM = "higher"  # the stratum of the universities in the list of school_or_university_name
CODES_STRATUM = "codes"  # the stratum of the list of CODE_TYPE with the letter codes of the regions
REGION_LEVEL_STRATUM = REGION_LEVEL.replace(" ", "_")  # the stratum of the list of district_or_county with the units of the level REGION_LEVEL

# ---- fit to the domain of the document ----
_ALL = frozenset(taxonomy.DOMAIN)
_EVERYDAY = frozenset({"family", "social", "assistant", "media"})  # private life and the press speak of every kind of organisation
_CARE = _EVERYDAY | {"health", "pharmacy", "insurance", "research", "nonprofit", "military", "hr", "legal", "police"}
_FAITH = _EVERYDAY | {"community", "nonprofit", "public_admin", "tax"}
_CLUBS = _EVERYDAY | {"community", "nonprofit", "education", "public_admin"}
_STAFF_OF_TECHNOLOGY = _ALL - {"software", "devops", "security", "it_helpdesk", "llm_ops", "adtech"}  # the persons of these documents are technical staff
_JUSTICE = _EVERYDAY | {"legal", "police", "public_admin", "immigration", "compliance", "nonprofit", "hr", "insurance", "military"}
# entity type -> stratum of its list -> the domains whose documents name an entry of the stratum (a water bill names no court, a device inventory
# no plumber). Every stratum of a type of this table stands here. A type that is not in the table fits every domain.
STRATUM_DOMAINS = {
    "public_body_name": {
        # not military: a call-up notice names the defence administration, not a court or the police of a city
        "justice_police": _EVERYDAY | {"legal", "police", "immigration", "public_admin", "compliance", "nonprofit"},
        "administration": _EVERYDAY | {"public_admin", "tax", "immigration", "military", "nonprofit", "payroll", "education", "legal", "compliance",
                                       "company_registry", "research", "logistics"},
    },
    "medical_facility_name": {"hospitals": _CARE, "practices": _CARE},
    "school_or_university_name": {"schools": _EVERYDAY | {"education", "public_admin", "nonprofit", "community"},
                                  "higher": _EVERYDAY | {"education", "recruitment", "hr", "research", "immigration"}},
    "bank_or_insurer_name": {
        "banks": _EVERYDAY | {"banking", "payments", "investment", "tax", "payroll", "real_estate", "legal", "company_registry", "compliance", "crypto", "retail",
                              "hr"},
        # not banking: a rate table and a bank statement name banks under the label "Bank", not a dental plan
        "insurers": _EVERYDAY | {"insurance", "health", "pharmacy", "automotive", "real_estate", "payroll", "hr", "legal", "travel", "tax", "investment"},
    },
    "association_or_club_name": {"sport": _CLUBS, "civic": _CLUBS},
    "religious_community_name": {"christian": _FAITH, "other": _FAITH},
    "care_or_custody_facility_name": {"care": _EVERYDAY | {"health", "nonprofit", "insurance", "pharmacy", "public_admin", "legal"},
                                      "custody": _EVERYDAY | {"legal", "police", "immigration", "public_admin", "nonprofit"}},
    "professional_firm_name": {
        "legal_office": _EVERYDAY | {"legal", "real_estate", "tax", "company_registry", "compliance", "banking", "investment", "insurance", "immigration", "hr",
                                     "payroll", "public_admin"},
        "health_shop": _EVERYDAY | {"pharmacy", "health", "insurance", "retail"},
    },
    "occupation_or_job_title": {"trades": _STAFF_OF_TECHNOLOGY, "care_education": _STAFF_OF_TECHNOLOGY, "services": _STAFF_OF_TECHNOLOGY, "office_public": _ALL,
                                "tech_culture": _ALL, "titles": _ALL},
    # wave 3 (M05, S09): the documents of law, of the police and of an authority, a screening of a client or of staff, and private life
    "administrative_sanction_or_proceeding": dict.fromkeys(("orders", "professional", "proceedings", "official"), _JUSTICE | {"company_registry", "recruitment"}),
    "security_or_supervision_measure": dict.fromkeys(("monitoring", "orders", "conditions", "official"), _JUSTICE),
    "suspicion_or_watchlist_flag": dict.fromkeys(("suspicion", "investigation", "watchlist"), _JUSTICE | {"banking", "payments", "investment", "crypto", "gambling"}),
    "traffic_offence_or_driving_ban": dict.fromkeys(("offences", "bans", "records", "points"), _JUSTICE | {"automotive", "logistics", "recruitment"}),
    "crime_victim_status": dict.fromkeys(("violence", "sexual", "abuse_trafficking"), _JUSTICE | {"health"}),
    "protected_witness_or_informant_status": dict.fromkeys(("witness", "informant", "programme"), _JUSTICE),
}
# The domains whose documents name a party or a union as an organisation.
# ---- the kinds of entry inside a placed list ----
# entity type -> kind -> the words that show the kind in a field label and in an entry, in the six languages: the rule of ORGANISATION_KINDS for
# the placed lists whose strata mix kinds. A label that names kinds carries only an entry that shows all of them ("Test diagnostique" carries a
# biopsy and no removal of a mole, "Surgery" no ECG, "Visa type" no residence permit). An imaging examination is also a test.
_IMAGING = (r"imag|radiolog|radiogra|\bradio\b|röntgen|x-ray|\bmri\b|\birm\b|mrt\b|\brmn?\b|\bct\b|-ct\b|\btc\b|\btac\b|\btdm\b|\bscan|tomogra|ultrasound|ultrason|ultrassom|"
            r"ultraschall|sonogra|ecogra|échogra|ecocardi|échocardi|echo|mammogra|mamogra|scintigra|szintigra|cintilogra|gammagra|\bpet\b|doppler|"
            r"duplex|angiogra|densitom|dichtemess|resonan|résonance|ressonân|bildgeb")
ENTRY_KINDS = {
    "procedure_or_surgery": {
        "surgery": _words(r"surg|chirurg|cirug|cirurg|quirúrg|operat|opérat|\bop\b|-op\b|operaç|ectom|ektom|otom|plast|transplant|trapianto|trasplante|greffe|"
                          r"bypass|pontage|resect|résect|resecc|resseç|resekt|ostéosynth|osteos[yií]nt|amputa|ligadur|ligation|c[eé]s[aá]r|kaiserschnitt|"
                          r"sectio|c-section|\btep\b|prothèse|prótesis|prótese|protesi|replacement"),
        "test": _words(r"\btests?\b|test\b|diagnos|exam|untersuch|prueba|exploraci|estudio|esame|accertament|biops|biópsi|punct|ponction|punktion|punción|"
                       r"puntura|punção|centes|zentese|\btap\b|metr[yi]|metría|gramm?[ea]?\b|holter|sc?op[iy]|skop|spiegelung|smear|frottis|citolog|"
                       r"zytolog|\bpap\b|function|funktion|ekg\b|\b(?:ecg|eeg|emg)\b|dosage|aspirat|ergometr|épreuve|prova de|analisi|tonometr|" + _IMAGING),
        "imaging": _words(_IMAGING),
        "therapy": _words(r"chemo|chimio|quimio|chemio|radioth|radioter|strahlenther|dialys|dialis|diális|\bcpap\b|\brcp\b|réanimation"),
    },
    "pregnancy_or_reproductive_status": {
        "contraception": _words(r"contrace|anticoncep|verhütung|pill|pilule|píldora|pílula|stérilet|\biud\b|\bdiu\b|spirale|condom|préservatif|preservativ|kondom"),
        "fertility": _words(r"fertil|fécond|fecund|kinderwunsch|\bivf\b|\bfiv\b|fivet|icsi|insémin|insemin|procréation|\bpma\b|assistida|asistida|befrucht"),
    },
    "immigration_status": {"visa": _words(r"\bvis[ao]s?\b|visum|visto")},
    "allergy_or_intolerance": {"intolerance": _words(r"intol|unverträglich")},
    # Label space v2: lists of unlike halves under one label id. The label of one half stands over no entry of the other half (review of wave
    # 2: "Contraception: frozen embryo transfer", "Organspendeausweis: Patientenverfügung", "HIV-Status: Trichomoniasis", "Hormonothérapie:
    # vaginoplastie", "Psicoterapia: ingreso involuntario", "Interruption de grossesse: fausses couches à répétition", "Exención: apto").
    "contraception_or_fertility_treatment": {
        "contraception": _words(r"contrace|contracc|anticoncep|anticoncez|verhütung|kontrazep|birth control|planificación familiar|planeamento familiar"),
        "fertility": _words(r"fertil|fécond|fecond|fecund|kinderwunsch|procréation|procriação|\bpma\b|assistida|asistida|assistita|befrucht"),
    },
    "sti_or_hiv_status": {
        # not "serology" alone: a serology is also of syphilis
        "hiv": _words(r"\bhiv|\bvih\b|\bsida\b|\baids\b|[iy]mmun[oe]?defi[cz]|inmunodeficiencia|imunodeficiência|s[eé]ro(?:posit|n[eé]gat|konver|conver)|"
                      r"sieroposit|sieronegat|soroposit|soronegat|viral load|charge virale|carga viral|carica virale|viruslast|virenlast|\bcd4\b"),
        "sti": _words(r"\bst[id]s?\b|\bist\b|\bits\b|\bets\b|\bdst\b|sexual|sessual|sexuel|geschlechtskrank|venér|vener"),
    },
    "psychotherapy_or_psychiatric_care": {
        "psychotherapy": _words(r"psychoth|psicoter|therap|thérap|terap|psycholog|psicol|psychanal|psicoan|psicanál"),
        "psychiatric": _words(r"psychiatr|psiquiatr|psiquiátr|psichiatr"),
    },
    "care_directive_or_donor_status": {
        "donor": _words(r"donor|donat|donneu|\bdon\b|donante|donador|donación|spende|donazion|dador|doador|doação"),
        # an order not to resuscitate is a directive too: a directive label carries it, a resuscitation label carries nothing else
        "directive": _words(r"directiv|direttiv|living will|advance|volontés|voluntad|testamento|instrucciones|verfügung|vollmacht|disposizion|\bdat\b|diretiva|"
                            r"biotestament|care plan|proxy|power of attorney|resus|réanim|reanim|rianim|\bdn[ai]?c?p?r\b|\bnfr\b|\bnr\b|full code"),
        "resuscitation": _words(r"resus|réanim|reanim|rianim|\bdn[ai]?c?p?r\b|\bnfr\b|\bnr\b|full code"),
    },
    "gender_affirming_care": {
        "hormone": _words(r"hormon|ormon|testoster|estrog|östrog|blocker|bloqu|blocc"),
        "surgery": _words(r"surg|chirurg|cirug|cirurg|operation|plast|ectom|ektom"),
    },
    "abortion_or_miscarriage": {
        "abortion": _words(r"abort|avort|abtreib"),
        "termination": _words(r"terminat|interru|abbruch|\biv[ge]\b|\bimg\b|\bile\b|induced|induzid|provocad|procurat|volunt|volont|medical abortion|surgical abortion"),
        "loss": _words(r"miscarr|fausse|fehlgeburt|still|totgeburt|\bmort|muerte|óbito|natimort|espont|spontan|\bloss\b|perte|pérdida|perda|perdita"),
    },
    "administrative_health_status": {
        "fitness": _words(r"\bfit\b|fitness|unfit|aptitud|\bapt[oa]\b|inapt|aptidão|tauglich|fähig|eignung|geeignet|idone|inabil"),
        "exemption": _words(r"exempt|exonér|exen[ct]|befrei|esenzion|esent|isen[çt]"),
    },
    "disability_degree_or_care_level": {
        "care": _words(r"\bcare\b|pflege|dependenc|dépendance|dependência|autosufficien|\bsoins\b"),
    },
    "self_harm_or_suicidality": {
        "suicide": _words(r"suic[ií]d|suizid|selbstmord|autoly|autolít|autolit|anticonservativ|death wish|désir de mort|envie de mourir|idées noires|"
                          r"deseos? de mor|desejo de morrer|desiderio di morte|todeswunsch|lebensmüde"),
        "self_harm": _words(r"self-?harm|self-?injur|self-?cut|self-?mutil|self-?poison|\bcutting|automutil|mutilat|auto-?agress|autolesi|autoles|autoinflig|"
                            r"autoinflitt|selbstverletz|scarif|coupures|overdose|surdosage|sobredosis|intoxic|avvelen"),
    },
    # Wave 3 (review): "Continent: European Union", "Trade bloc: Europe" and "Watchlist status: prime suspect" stood in the draws. A continent
    # shows its kind by its name, a union of states by its words; a hit or an entry on a list by its words or by its stratum.
    "supranational_area": {
        "continent": _words(r"contin|kontinent|^(?:europ[ae]|asi[ae]n?|ásia|afri(?:ca|que|ka)|áfrica|am[eé]ri(?:ca|que|ka)|north america|south america|"
                            r"amérique du (?:nord|sud)|am[eé]rica del? (?:norte|sur|nord|sud)|américa do (?:norte|sul)|norteamérica|sudamérica|nordamerika|"
                            r"südamerika|oc[eé]an[ií][ae]|ozeanien|antarctica|antarctique|ant[aá]rtida|antarktis|antartide|antártica)$"),
        "union": _words(r"union|unión|união|unione|\beu\b|\bue\b|schengen|eurozon|zone euro|zona euro|econ[oóô]mi|wirtschaftsraum|\bewr\b|benelux|mercosu[rl]|"
                        r"trade|bloc|staatenbund"),
    },
    "suspicion_or_watchlist_flag": {
        "watchlist": _words(r"watch-?list|vigilanc|vigilânc|sorveglianz|beobachtungsliste|surveillance"),
        "wanted": _words(r"fahndung|wanted|recherch|busca|ricerca"),
    },
}
# entity type -> stratum of its list -> the kinds of an entry that shows no kind word ("hernie inguinale" among the operations). A stratum that
# mixes kinds is not here: such an entry stands only under a label that names no kind.
ENTRY_STRATUM_KINDS = {
    "procedure_or_surgery": {"surgery_ortho_general": frozenset({"surgery"}), "surgery_other": frozenset({"surgery"})},
    "contraception_or_fertility_treatment": {"contraception": frozenset({"contraception"}), "fertility": frozenset({"fertility"})},
    # an entry without an HIV word is another infection, in both strata (the stratum "hiv" of the lists also holds syphilis and chlamydia)
    "sti_or_hiv_status": {"hiv": frozenset({"sti"}), "sti": frozenset({"sti"})},
    "psychotherapy_or_psychiatric_care": {"therapies": frozenset({"psychotherapy"}), "psychiatric_care": frozenset({"psychiatric"}),
                                          "official": frozenset({"psychiatric"})},
    "administrative_health_status": {"fitness": frozenset({"fitness"})},
    "suspicion_or_watchlist_flag": {"watchlist": frozenset({"watchlist"})},
}
# "Operation/Untersuchung", "Examen ou intervention": the label carries each of its parts. Not the Portuguese article after a preposition
# ("Aptidão para o trabalho" is one label: its part "trabalho" carried every entry, also an exemption).
LABEL_ALTERNATIVES = re.compile(r"\s*/\s*|\s+(?:or|ou|oder|e)\s+|(?<!para)(?<!com)(?<!sobre)\s+o\s+")


# ICD-10 codes that only one sex has, and codes of an age: (the codes, the youngest age, the oldest age)
SEXED_CODES = {"F": re.compile(r"^(?:C5[0-8]|D05|D25|E28|N[7-9]|O)"), "M": re.compile(r"^(?:C6[0-3]|N4)")}
CODE_AGES = ((re.compile(r"^P"), 0, 0), (re.compile(r"^O"), 15, 50), (re.compile(r"^(?:G30|F0[0-3]|H25|H35\.3|M8[01]|N95|G20|J44)"), 45, 130))
UNION_OR_PARTY_DOMAINS = _EVERYDAY | {"community", "hr", "payroll", "nonprofit", "workplace", "research", "legal", "public_admin"}
SCHOOL_YEARS = 2  # a pupil of a class is at most this much older than the age at which the class starts (the year itself, one year repeated)


def _classes(first_age: int, *names: str) -> dict[str, int]:
    """School classes that follow each other year by year, from the age at which the first one starts."""
    return {name: first_age + index for index, name in enumerate(names)}


# country -> school class -> the age at which a pupil starts it. Every entry of the lists of school_class_or_year stands here (a test checks it).
SCHOOL_AGES = {
    "US": {"Preschool": 3, "Pre-K": 4, "Kindergarten": 5, "freshman": 14, "sophomore": 15, "junior": 16, "senior": 17}
          | _classes(6, "1st grade", "2nd grade", "3rd grade", *(f"{year}th grade" for year in range(4, 13))),
    "GB": {"Nursery": 3, "Reception": 4, "Lower Sixth": 16, "Upper Sixth": 17} | _classes(5, *(f"Year {year}" for year in range(1, 14))),
    "IE": _classes(4, "Junior Infants", "Senior Infants", "First Class", "Second Class", "Third Class", "Fourth Class", "Fifth Class", "Sixth Class",
                   "First Year", "Second Year", "Third Year", "Transition Year", "Fifth Year", "Sixth Year"),
    "AU": {"Preschool": 4, "Kindergarten": 5, "Pre-primary": 5, "Prep": 5, "Foundation": 5} | _classes(6, *(f"Year {year}" for year in range(1, 13))),
    "CA": {"Pre-Kindergarten": 4, "Junior Kindergarten": 4, "Senior Kindergarten": 5, "Kindergarten": 5} | _classes(6, *(f"Grade {year}" for year in range(1, 13))),
    "FR": _classes(3, "petite section", "moyenne section", "grande section", "CP", "CE1", "CE2", "CM1", "CM2", "6e", "5e", "4e", "3e", "seconde", "première",
                   "terminale"),
    "BE": _classes(3, "1re maternelle", "2e maternelle", "3e maternelle", "1re primaire", "2e primaire", "3e primaire", "4e primaire", "5e primaire",
                   "6e primaire", "1re secondaire", "2e secondaire", "3e secondaire", "4e secondaire", "5e secondaire", "6e secondaire"),
    "CH_FR": {"1re enfantine": 4, "2e enfantine": 5} | _classes(4, "1P", "2P", "3P", "4P", "5P", "6P", "7P", "8P", "9e", "10e", "11e", "1re année de gymnase",
                                                                 "2e année de gymnase", "3e année de gymnase", "4e année de gymnase"),
    "QC": _classes(4, "prématernelle", "maternelle", "1re année", "2e année", "3e année", "4e année", "5e année", "6e année", "1re secondaire",
                   "2e secondaire", "3e secondaire", "4e secondaire", "5e secondaire"),
    "ES": _classes(3, "1.º de infantil", "2.º de infantil", "3.º de infantil", "1.º de primaria", "2.º de primaria", "3.º de primaria", "4.º de primaria",
                   "5.º de primaria", "6.º de primaria", "1.º de ESO", "2.º de ESO", "3.º de ESO", "4.º de ESO", "1.º de bachillerato", "2.º de bachillerato"),
    "MX": _classes(3, "1.º de preescolar", "2.º de preescolar", "3.º de preescolar", "1.º de primaria", "2.º de primaria", "3.º de primaria",
                   "4.º de primaria", "5.º de primaria", "6.º de primaria", "1.º de secundaria", "2.º de secundaria", "3.º de secundaria",
                   "1.º de preparatoria", "2.º de preparatoria", "3.º de preparatoria"),
    "AR": _classes(3, "Sala de 3", "Sala de 4", "Sala de 5", "1° grado", "2° grado", "3° grado", "4° grado", "5° grado", "6° grado", "7° grado")
          | _classes(12, "1° año", "2° año", "3° año", "4° año", "5° año", "6° año"),
    "CO": _classes(3, "Prejardín", "Jardín", "Transición", "1.º de primaria", "2.º de primaria", "3.º de primaria", "4.º de primaria", "5.º de primaria",
                   "6.º de secundaria", "7.º de secundaria", "8.º de secundaria", "9.º de secundaria", "10.º de media", "11.º de media"),
    "DE": {"Vorschule": 5, "Vorklasse": 5, "Einführungsphase": 15, "Qualifikationsphase 1": 16, "Qualifikationsphase 2": 17}
          | _classes(6, *(f"{year}. Klasse" for year in range(1, 14))),
    "AT": {"Vorschulklasse": 5, "Maturaklasse": 17} | _classes(6, *(f"{year}. Klasse" for year in range(1, 14))),
    "CH_DE": {"1. Kindergarten": 4, "2. Kindergarten": 5} | _classes(6, *(f"{year}. Klasse" for year in range(1, 10)))
             | _classes(12, "1. Sek", "2. Sek", "3. Sek") | _classes(14, "1. Gymi", "2. Gymi", "3. Gymi", "4. Gymi"),
    "IT": _classes(6, "prima elementare", "seconda elementare", "terza elementare", "quarta elementare", "quinta elementare", "prima media", "seconda media",
                   "terza media", "prima superiore", "seconda superiore", "terza superiore", "quarta superiore", "quinta superiore"),
    "PT": {"Creche": 0, "Pré-escolar": 3} | _classes(6, *(f"{year}.º ano" for year in range(1, 13))),
    "BR": {"Berçário": 0, "Creche": 1, "Maternal I": 2, "Maternal II": 3, "Pré I": 4, "Pré II": 5} | _classes(6, *(f"{year}.º ano" for year in range(1, 10)))
          | _classes(15, "1.ª série", "2.ª série", "3.ª série"),
}
# The formats of the codes of a region, where the taxonomy names the code of the country; a code of two letters of another country has the general format.
REGION_CODE_FORMATS = {"BR": "BR UF", "CH_FR": "CH canton", "CH_DE": "CH canton"}
TWO_LETTER_CODE = "two-letter code"
CODE_FORMATS = frozenset({TWO_LETTER_CODE, *REGION_CODE_FORMATS.values()})  # the name of a region never has one of these formats
# The short names of Made.format for the values that code builds and that have no format of the taxonomy in a country or a language.
OWN_FORMATS = {
    "person_family_name": ("surname alone",), "postal_address_full": ("standard layout",), "street_address_line": ("number first", "number last"),
    "place_of_birth": ("place of birth",), "company_name": ("plain name",), "union_or_party_name": ("union or party",), "country": (FILE_COUNTRY_CODE,),
    "family_composition": ("number of children",), "religious_membership": ("community",), "family_history_condition": ("relative",),
}
_code_formats = set(map(taxonomy.description_of, taxonomy.verified_formats(CODE_TYPE)))
if not CODE_FORMATS | {ISO_CODE} <= _code_formats:
    raise ValueError(f"{CODE_TYPE}: the taxonomy has no verified format for one of {TWO_LETTER_CODE!r}, {ISO_CODE!r}, {sorted(REGION_CODE_FORMATS.values())}")


@dataclass(frozen=True)
class Phrase:
    """A carrier phrase of a list entry: the labelled span is text[start:end]."""

    text: str
    start: int
    end: int
    sex: str
    cue: str  # the words of the phrase before or after the span


@dataclass(frozen=True, eq=False)
class Entry:
    """An entry of a wide list. Two entries are equal only when they are the same object: the lists are read once (_found), and a cache that is
    keyed by an entry (_entry_format) then needs no hash over its phrases."""

    value: str
    sex: str  # F, M or any: the persons the value fits
    stratum: str
    format: str  # the format description of the stratum, or ""
    labels: str  # the key of its field labels; "" for an entry that stands in phrases only (its stratum, or a term that every phrase denies)
    local: bool  # from the list of the country, not of the language
    phrases: tuple[Phrase, ...]


def in_language(country: str, lang: str) -> bool:
    """True if the language is the language of the country: the lists and the field labels exist for these pairs only."""
    return country in taxonomy.LANGUAGE_COUNTRIES.get(lang, ())


def scope_file(scope: str) -> Path:
    """The file of a language or a country. Language files have a prefix: where the file system ignores case, it.json and IT.json are one file."""
    return WIDE_POOLS / (f"lang_{scope}.json" if scope in taxonomy.LANGUAGE_COUNTRIES else f"{scope}.json")


@functools.cache
def _lists(scope: str) -> dict:
    return json.loads(scope_file(scope).read_text())["lists"]


def cue_of(text: str, start: int, end: int) -> str:
    """The cue of a phrase that holds a value at text[start:end]: its words before the value, or after it when nothing stands before, without the
    punctuation at the ends. "" when the phrase has no word outside the value."""
    return text[:start].lstrip(EDGE_PUNCTUATION + ".").rstrip(EDGE_PUNCTUATION) or text[end:].strip(EDGE_PUNCTUATION + ".")


def outside_word(piece: str, lang: str) -> str:
    """The first word of a labelled piece when that word stands outside the span of an annotated class (OUTSIDE_FIRST_WORDS) and the piece is no
    status that is one term (WHOLE_STATUS_TERMS). Else ""."""
    folded = piece.casefold()
    first = _FIRST_WORD.match(folded)
    if first is None or first.group(1) not in OUTSIDE_FIRST_WORDS[lang]:
        return ""
    return "" if any(folded == term or folded.startswith(term + " ") for term in WHOLE_STATUS_TERMS[lang]) else first.group(1)


def denies(before: str, lang: str) -> bool:
    """True if the words before the span of a phrase deny its term: one of the last two is a negation word ("has no [convictions]", "pas
    d'[antécédents judiciaires]", "is not an [organ donor]"), or the clause that leads to the span holds a phrase of denial (DENIAL_PHRASES:
    "denies [illicit drug use]", "nie toute consommation de [drogues illicites]"). The clause starts after the last punctuation mark or word
    of cause (CAUSE_WORDS), and a phrase with only the word of means (MEANS_WORD) between it and the span denies nothing."""
    folded = before.casefold()
    if any(word in NEGATION_WORDS[lang] for word in _WORD.findall(folded)[-2:]):
        return True
    clause = " ".join(_WORD.findall(_CLAUSE_END[lang].split(folded)[-1]))
    return bool(_DENIAL[lang].search(f" {clause} "))


def _label_key(raw: dict, phrases: tuple[Phrase, ...], lang: str) -> str:
    """The key of the field labels of a saved entry. "" for a term that every phrase of the entry denies ("has no [convictions]", "kein
    [Impfschutz]", "denies [illicit drug use]"): under a field label the term alone would state the opposite fact, so the entry stands in
    phrases only."""
    denied = bool(phrases) and all(denies(phrase.text[:phrase.start], lang) for phrase in phrases)
    return "" if denied else raw.get("labels", "")


def _phrase(text: str, sex: str) -> Phrase:
    start, end = text.index("["), text.index("]") - 1
    plain = text.replace("[", "").replace("]", "")
    return Phrase(plain, start, end, sex, cue_of(plain, start, end))


def _spelled(text: str, country: str) -> str:
    """A text of a language list as the country writes it."""
    return text.replace("ß", "ss") if country in NO_ESZETT else text


def _is_local(text: str, country: str) -> bool:
    """False when the text holds a spelling or a word that only other countries of the language use."""
    return country not in FOREIGN_SPELLING or FOREIGN_SPELLING[country].search(text) is None


def _language_entry(raw: dict, lang: str, country: str) -> Entry | None:
    """An entry of a language list for a country: without the phrases that another country spells differently or that have no cue, None when nothing
    is left."""
    value = _spelled(raw["value"], country)
    phrases = tuple(_phrase(_spelled(carrier["text"], country), carrier["sex"]) for carrier in raw.get("carriers", ()))
    usable = tuple(phrase for phrase in phrases if phrase.cue and _is_local(phrase.text, country))
    if not _is_local(value, country) or (phrases and not usable):
        return None
    return Entry(value, raw.get("sex", ANY), raw["stratum"], raw["format"], _label_key(raw, usable, lang), False, usable)  # only placed lists state a sex


def _country_entry(raw: dict, lang: str) -> Entry:
    phrases = tuple(phrase for carrier in raw.get("carriers", ()) if (phrase := _phrase(carrier["text"], carrier["sex"])).cue)
    return Entry(raw["value"], raw.get("sex", ANY), raw["stratum"], raw["format"], _label_key(raw, phrases, lang), True, phrases)


@functools.cache
def _found(type_id: str, lang: str, country: str) -> tuple[Entry, ...]:
    """The entries of an entity type for a document: the list of the language, then the list of the country, each value once."""
    of_language = (_language_entry(raw, lang, country) for raw in _lists(lang).get(type_id, {"entries": ()})["entries"])
    of_country = (_country_entry(raw, lang) for raw in _lists(country).get(type_id, {"entries": ()})["entries"])
    found: dict[tuple[str, str], Entry] = {}
    for entry in (*of_language, *of_country):
        if entry is not None:
            found.setdefault((entry.value.casefold(), entry.sex), entry)
    return tuple(found.values())


def _entries(type_id: str, lang: str, country: str) -> tuple[Entry, ...]:
    """The entries of an entity type for a document. LookupError when the lists hold none."""
    entries = _found(type_id, lang, country)
    if not entries:
        raise LookupError(f"{type_id}: no list for the language {lang} or the country {country} in {WIDE_POOLS}")
    return entries


@functools.cache
def _labels(label_key: str, lang: str, country: str) -> tuple[str, ...]:
    """The field labels of a label key for a country."""
    labels = tuple(_spelled(label, country) for label in _lists(lang)[FIELD_LABELS]["labels"][label_key])
    return tuple(label for label in labels if _is_local(label, country) and _is_local(label.lower(), country))  # the patterns are written for running text


def _format(type_id: str, context: Context, description: str, name: str) -> str:
    """Made.format: the description when the taxonomy offers this format to the document, else the short name."""
    return description if description in common.descriptions(type_id, context.country, context.lang) else name


def _one(descriptions: list[str]) -> str:
    """The description, when all formats of the list have the same one. Else ""."""
    return descriptions[0] if len(set(descriptions)) == 1 else ""


@functools.cache
def _named_formats(type_id: str, country: str, lang: str) -> tuple[str, str]:
    """The one format of an entity type that names the language of the document, and the one that names its country ("" for none or several)."""
    forms = taxonomy.formats_for(type_id, country, lang)
    of_language = _one([taxonomy.description_of(form) for form in forms if lang in taxonomy.format_languages(form)])
    return of_language, _one([taxonomy.description_of(form) for form in forms if taxonomy.format_names_country(form, country)])


@functools.cache
def _entry_format(type_id: str, country: str, lang: str, structured: bool, entry: Entry) -> str:
    descriptions = common.descriptions(type_id, country, lang)
    if entry.format in descriptions:
        return entry.format
    if entry.labels and not entry.phrases:
        # the codes of a country have one format, so that a column of codes has one: two letters only where every code of the country has two
        codes = [other.value for other in _found(type_id, lang, country) if other.stratum == entry.stratum]
        two_letters = TWO_LETTER_CODE if all(len(code) == 2 and code.isalpha() for code in codes) else ""
        code_format = REGION_CODE_FORMATS.get(country, two_letters) if type_id == CODE_TYPE else ""
        return code_format if code_format in descriptions else entry.stratum.replace("_", " ")
    of_language, of_country = _named_formats(type_id, country, lang)
    of_form = FORM_FIELD if structured and FORM_FIELD in descriptions else ""
    return (of_country if entry.local and of_country not in CODE_FORMATS else "") or of_language or of_form or entry.stratum.replace("_", " ")


def format_of(type_id: str, context: Context, entry: Entry) -> str:
    """Made.format of a list entry: the format of its stratum when the taxonomy offers it to the document; else, for a code of a form (it has no
    phrase), the format of the codes of the regions of the country (REGION_CODE_FORMATS, codes of two letters) or the name of the stratum; else, for a term or a name,
    the one format that names the country (for an entry of the country list; never the format of a code) or the language of the document; else
    "form field" under a field label, when the type has this format; else the name of the stratum."""
    return _entry_format(type_id, context.country, context.lang, _structured(context), entry)


def _fits(sex: str, context: Context) -> bool:
    return sex in (ANY, context.person.sex)


def _structured(context: Context) -> bool:
    """True on a field or cell layout: the value stands under a field label."""
    return context.field or context.cell


def _carries(label: str, value: str) -> bool:
    """True if a field label can carry a value: the label does not hold the value, for a longer value in any case."""
    return value not in label and (len(value) < MIN_DISTINCT_FROM_LABEL or value.casefold() not in label.casefold())


# A field label of a full name that puts the surname first ("Cognome e nome", "Name, Vorname", "apellidos_y_nombre"), as the words of its
# key. The value of person_full_name starts with the given name, so such a label is not its label: it belongs to person_name_listed_form.
SURNAME_FIRST_LABEL = re.compile(r"(?:cognome|apellidos?|nachname|familienname|name|surname|last name|family name|nom|nom de famille|sobrenomes?|apelidos?)"
                                 r"(?: (?:e|ed|y|et|und|and))? (?:nome|nombres?|vornamen?|given names?|first names?|forenames?|prenoms?)(?: |$)")


def _type_labels(type_id: str, context: Context) -> tuple[str, ...]:
    """The field labels of an entity type in the country of the document. A full name gets no label that puts the surname first, when the
    list holds another label."""
    labels = common.field_labels(type_id, context.lang, context.country)
    if type_id != "person_full_name":
        return labels
    return tuple(label for label in labels if not SURNAME_FIRST_LABEL.match(labels_in_style([label], "snake")[0].replace("_", " "))) or labels


def _cue_word(rng: random.Random, type_id: str, context: Context) -> str:
    """A field label of the entity type as a cue word of running text: not a column name or a key of a data export, and without the capital letter
    of a form label where the label is ordinary words ("postal code", but "ZIP code" and the German "Postleitzahl")."""
    label = rng.choice([label for label in _type_labels(type_id, context) if not EXPORT_KEY.fullmatch(label)])
    return label[0].lower() + label[1:] if context.lang != "de" and label[1:] == label[1:].lower() else label


def _brought(way: common.Way, format: str) -> str:
    """Made.format of a value that the person brings and that no maker writes in another way (a surname with a particle, a town of two words): a
    further row of a column has the format of the first row, because make() takes one format per column."""
    return way.first.format if way.first is not None else format


def _shown(labels: tuple[str, ...], english: tuple[str, ...], lang: str, document_type: str, style: str, english_keys: bool) -> tuple[str, ...]:
    """common.sheet_labels for a sheet that is given by its parts: the labels as a sheet of this language, document type, label style and
    key language shows them."""
    in_english = lang == common.ENGLISH
    return common.shown_labels(labels, document_type, style, english_keys or in_english, labels if in_english else english)


def _under(way: common.Way, context: Context, type_id: str, value: str, labels: tuple[str, ...], format: str, english: tuple[str, ...] | None = None) -> Made:
    """A value under a field label, which is its cue: "label: value" when the value needs a carrier (a placed type, a short value), else the value as
    its own text. The label is one of `labels` that can carry the value and that the sheet can show (common.labels_for: the domain of the document,
    the label style and the key language of the sheet). `english` are the labels of the same field in English, from which a sheet of another
    language with English keys takes its key: the English labels of the entity type when the caller gives none. A further row of a column
    stands under the label of the first row; Unfit when that label cannot carry the value."""
    carrying = [label for label in labels if _carries(label, value)]
    if way.first is None and not carrying:
        raise ValueError(f"{type_id}: no field label of {labels} can carry the value {value!r}")
    in_english = [label for label in (common.english_labels(type_id) if english is None else english) if _carries(label, value)]
    usable = [label for label in common.labels_for(carrying, context, in_english) if _carries(label, value)] if carrying else []  # "maritalStatus" holds "S"
    if way.first is not None and way.first.cue not in usable:
        raise Unfit(f"{type_id}: the label {way.first.cue!r} of the first row of the column cannot carry the value {value!r}")
    if not usable:
        raise Unfit(f"{type_id}: no field label in the label style {context.label_style} can carry the value {value!r}")
    label = way.first.cue if way.first is not None else way.rng.choice(usable)
    if taxonomy.ENTITY[type_id].match == "placed_occurrence" or len(value) < taxonomy.MIN_FREE_MATCH_LENGTH:
        return way.styled(inside(f"{label}{FIELD_SEPARATOR.get(context.lang, ': ')}{value}", value, format, label))
    return way.styled(whole(value, format, label))


def _in_phrase(way: common.Way, context: Context, kind: str, value: str, format: str) -> Made:
    """A value in a hand-written phrase of CARRIERS that fits the sex of the person. The cue is the phrase without the value. The phrases of a
    surname hold a title: Unfit for a person under 16. The phrases of a given name are greetings: Unfit in a document that greets no one by
    the given name (a decision of an office, a report)."""
    if kind == "family" and common.age_in_years(context) < common.TITLE_AGE:
        raise Unfit(f"a surname stands after a title in a phrase, and a person under {common.TITLE_AGE} years has no title")
    if kind == "given" and context.document_type and context.layout not in GREETING_LAYOUTS and context.domain not in _EVERYDAY:
        raise Unfit(f"a greeting with the given name (\"Ciao Omar\") does not stand in a document of the layout {context.layout}")
    usable = [template for template, sex in CARRIERS[kind][context.lang] if _fits(sex, context) and template.replace("{v}", value).count(value) == 1]
    if not usable:
        raise ValueError(f"no {kind} phrase of {context.lang} can carry the value {value!r}")
    made = inside(way.rng.choice(usable).replace("{v}", value), value, format)
    return way.styled(dataclasses.replace(made, cue=cue_of(made.text, made.start, made.end)))


def _plain(way: common.Way, context: Context, type_id: str, value: str, format: str, kind: str = "") -> Made:
    """A value of a free-match type whose shape shows its class: under a field label of the type on a field or cell layout; else its own text, or
    in a phrase of CARRIERS[kind] when it is too short to be matched freely."""
    if _structured(context):
        return _under(way, context, type_id, value, _type_labels(type_id, context), format)
    if len(value) >= taxonomy.MIN_FREE_MATCH_LENGTH:
        return way.styled(whole(value, format))
    return _in_phrase(way, context, kind, value, format)


def _carries_entry(type_id: str, label: str, entry: Entry) -> bool:
    """True if a field label can stand over an entry of a placed list whose strata mix kinds (ENTRY_KINDS): the entry shows every kind that
    the label names, by its words or by its stratum. A label of alternatives ("Operation/Untersuchung") carries what one of its parts
    carries, and a label that names no kind ("Procedure") carries every entry."""
    shown = _kinds(type_id, entry.value) or ENTRY_STRATUM_KINDS.get(type_id, {}).get(entry.stratum, frozenset())
    return any(_kinds(type_id, part) <= shown for part in LABEL_ALTERNATIVES.split(label))


def _entry_labels(entry: Entry, lang: str, country: str) -> tuple[str, ...]:
    """The field labels that can carry a list entry: of the level or the school system of the country, else of the label key of the entry.
    The label follows the entry: it names no other kind of procedure, status or permit than the entry is (_carries_entry)."""
    labels = COUNTRY_LABELS[entry.labels](country, entry) if entry.labels in COUNTRY_LABELS else _labels(entry.labels, lang, country)
    return _carrying_entry(entry, labels)


def _carrying_entry(entry: Entry, labels: tuple[str, ...]) -> tuple[str, ...]:
    """The labels of a list that can stand over a list entry: no label that names another kind than the entry is, none that holds the entry."""
    type_id = entry.labels.split("/")[0]
    if type_id in ENTRY_KINDS:
        labels = tuple(label for label in labels if _carries_entry(type_id, label, entry))
    return tuple(label for label in labels if _carries(label, entry.value))


def _english_entry_labels(entry: Entry) -> tuple[str, ...]:
    """The labels in English of the field of a list entry, for a sheet of another language with English keys: the labels of its label key in
    the English list, or the English words for the level of a region and for a school class (ENGLISH_COUNTRY_LABELS)."""
    labels = ENGLISH_COUNTRY_LABELS[entry.labels] if entry.labels in COUNTRY_LABELS else tuple(_lists(common.ENGLISH)[FIELD_LABELS]["labels"][entry.labels])
    return _carrying_entry(entry, labels)


@functools.cache
def _usable(type_id: str, lang: str, country: str, sex: str, structured: bool) -> tuple[Entry, ...]:
    """The entries of a placed list for a person of this sex: with a field label on a field or cell layout, else with a phrase that fits the sex."""
    fitting = [entry for entry in _found(type_id, lang, country) if entry.sex in (ANY, sex)]
    if structured:
        return tuple(entry for entry in fitting if entry.labels and _entry_labels(entry, lang, country))
    return tuple(entry for entry in fitting if any(phrase.sex in (ANY, sex) for phrase in entry.phrases))


@functools.cache
def _like_first_row(type_id: str, lang: str, country: str, sex: str, format: str, label: str, document_type: str, style: str, english_keys: bool) -> tuple[Entry, ...]:
    """The entries of a placed list that a further row of a column can take for a person of this sex: those with the format of the first row
    whose field labels, as a sheet of this document type, label style and key language shows them, hold the label of the first row."""
    return tuple(entry for entry in _usable(type_id, lang, country, sex, True) if _entry_format(type_id, country, lang, True, entry) == format
                 and label in _shown(_entry_labels(entry, lang, country), _english_entry_labels(entry), lang, document_type, style, english_keys))


def _of_age(type_id: str, value: str, age: int) -> bool:
    """True if a person of this age can have the entry of the list: the ages of the first line of ENTRY_AGES whose words the entry holds."""
    return next((low <= age <= high for words, low, high in ENTRY_AGES[type_id] if words.search(value)), True)


def _smoked_since(value: str, age: int) -> bool:
    """True if a person of this age can have smoked for the years or the pack-years that a tobacco value states (SMOKING_YEARS)."""
    return all(int(years) + TEENAGER <= age for years in SMOKING_YEARS.findall(value))


def _min_age(type_id: str, country: str) -> int:
    """The youngest age in years at which a person can have a value of the entity type."""
    return common.criminal_age(country) if type_id in CRIMINAL_LAW_TYPES else MIN_AGES.get(type_id, 0)


# entity type -> stratum of its list -> the words that the scene of the document type says when a document names an entry of the stratum
# (sheet reading of round 4: the supreme court as the public body of a grant application of a cultural association, with the website of
# the court). A document of law or of the police names a court or a police office in every case.
STRATUM_SCENES = {"public_body_name": {"justice_police": re.compile(
    r"court|judge|justice|police|prosecut|tribunal|offen[cs]e|crim|custody|\bfines?\b|lawyer|sentence|detain|arrest|convict|hearing|lawsuit|bailiff", re.IGNORECASE)}}
LAW_DOMAINS = frozenset({"legal", "police"})


def _in_document(type_id: str, stratum: str, context: Context) -> bool:
    """True if a document of the type names an entry of this stratum: its domain is one of law, or its scene says a word of the stratum
    (STRATUM_SCENES). Every stratum that is not in the table fits."""
    words = STRATUM_SCENES.get(type_id, {}).get(stratum)
    return words is None or context.domain in LAW_DOMAINS or common.scene_says(words, context.document_type)


def _in_domain(type_id: str, stratum: str, domain: str) -> bool:
    """True if a document of the domain names an entry of this stratum of the list of the entity type (STRATUM_DOMAINS). A value that is made
    outside a sheet (domain "") takes every entry."""
    return not domain or type_id not in STRATUM_DOMAINS or domain in STRATUM_DOMAINS[type_id][stratum]


def _home_region(context: Context, usable: tuple[Entry, ...]) -> tuple[Entry, ...]:
    """The entries of region_or_state that name the first-level region in which the home of the person lies (common.Area): the region of the
    home, or, where a form of the country names a unit below the first level as the region of a home (a département, a county: a value of
    district_or_county), the region around it. A larger area around the home (Patagonia) is an entry too. None for a home that the list
    places in no region, and for a military post office. In running text: none for a region without a phrase that shows its level
    (_region_phrases)."""
    lies = common.home(context).area
    return tuple(entry for entry in usable if entry.value in (lies.region, *lies.around) and (_structured(context) or _region_phrases(entry, context)))


def _first_words(labels: tuple[str, ...]) -> re.Pattern:
    """The first words of some field labels as one pattern of whole words, without case ("State/Territory" gives "state")."""
    words = sorted({re.match(r"[^\W\d_]+", label).group().casefold() for label in labels})
    return re.compile(rf"(?<![^\W_])(?:{'|'.join(map(re.escape, words))})(?![^\W_])" if words else r"(?!)", re.IGNORECASE)


@functools.cache
def _level_words(country: str) -> tuple[re.Pattern, re.Pattern]:
    """The words that name the first level of a country (the first words of REGION_LABELS: state, Kanton, comunidad, distrito) and the words
    that name a unit below it (of DISTRICT_LABELS, levels REGION_LEVEL and COUNTY: county, département, provincia in Spain, Landkreis)."""
    below = tuple(label for level in (REGION_LEVEL, COUNTY) for label in DISTRICT_LABELS[country].get(level, ()))
    return _first_words(tuple(label for labels in REGION_LABELS[country].values() for label in labels)), _first_words(below)


def _region_phrases(entry: Entry, context: Context) -> list[Phrase]:
    """The phrases of a first-level region that say where the person lives (_home_phrases) and that show the level of the name (decision
    S05, review of wave 3):
    - no phrase with the word of a unit below the first level: "vive en la provincia de [Madrid]" names a province of Spain, which is a
      district (LOCATION);
    - for a name that is also a town, a country or a plain word (gazetteer.kind is not a region: Berlin, New York, Georgia, Norte) only a
      phrase with a word of the first level ("im Kanton [Bern]", "no distrito de [Aveiro]", "en la provincia de [Mendoza]" in Argentina)
      or with the article that only the region takes ("au [Québec]"). The maker of a town writes "wohnhaft in [Berlin]" with the class
      LOCATION: the same string must not have two classes."""
    first_level, below = _level_words(context.country)
    phrases = [phrase for phrase in _home_phrases(entry, context) if not below.search(phrase.text[:phrase.start] + " " + phrase.text[phrase.end:])]
    if gazetteer.kind(entry.value) == gazetteer.REGION:
        return phrases
    articles = REGION_ARTICLES.get(context.country, ())
    return [phrase for phrase in phrases if first_level.search(phrase.text[:phrase.start] + " " + phrase.text[phrase.end:])
            or (articles and phrase.text[:phrase.start].endswith(articles))]


def _home_phrases(entry: Entry, context: Context) -> list[Phrase]:
    """The phrases of a region that fit the sex of the person and say that the person lives there: not a phrase about another time or place
    (ELSEWHERE_PHRASE)."""
    return [phrase for phrase in entry.phrases if _fits(phrase.sex, context) and not ELSEWHERE_PHRASE.search(phrase.text)]


def _stated_sex(usable: tuple[Entry, ...], generator: random.Random) -> tuple[Entry, ...]:
    """The entries of gender_or_sex that one person draws from: those that state the sex of the person (female, F), or, for OTHER_GENDER_SHARE
    of the persons, those that fit every person (non-binary, X, other). A draw over all entries gives more than half of the persons of a
    record set the value "non-binary" or "other"."""
    stated = tuple(entry for entry in usable if entry.sex != ANY)
    other = tuple(entry for entry in usable if entry.sex == ANY)
    if not stated or not other:
        return usable
    return other if generator.random() < OTHER_GENDER_SHARE else stated


LETTER_CODE = 2  # a gender value of at most this length is a code of a form (F, M, X, w, d); a longer one is a word


def _gender_styles(type_id: str, lang: str, country: str) -> dict[str, tuple[Entry, Entry]]:
    """The ways in which a form or a file states the sex of a person: one pair of entries of the list for a woman and a man each, by its
    name ("F/M", "female/male", "Frau/Mann"). The list holds the entries of a way one after the other; a letter code pairs with a letter
    code and a word with a word."""
    by_sex = {sex: [entry for entry in _found(type_id, lang, country) if entry.sex == sex] for sex in "FM"}
    pairs = []
    for coded in (True, False):
        women, men = ([entry for entry in by_sex[sex] if (len(entry.value) <= LETTER_CODE) == coded] for sex in "FM")
        pairs += zip(women, men, strict=False)
    return {f"{woman.value}/{man.value}": (woman, man) for woman, man in pairs}


def _in_gender_style(way: common.Way, context: Context, usable: tuple[Entry, ...]) -> tuple[Entry, ...]:
    """The entries of gender_or_sex that the person can take in the way of writing of the value (Made.style): one pair of the list, as "F/M"
    or "female/male". A column of a record set has one way in all its rows (the maker contract; on the plan of round 3, 79 of 94 gender
    columns mixed "M" and "female"). An entry that fits every person (X, non-binary) is a letter code in a column of letter codes and a
    word in a column of words. Unfit when the list gives the person no entry in the way of the first row."""
    styles = _gender_styles("gender_or_sex", context.lang, context.country)
    woman, man = styles[way.pick(tuple(styles), rng=common.owned(context.person, "gender_style"))]  # on a first row the person owns the way
    coded = len(woman.value) <= LETTER_CODE
    third = next((entry for entry in _found("gender_or_sex", context.lang, context.country) if entry.sex == ANY and (len(entry.value) <= LETTER_CODE) == coded), None)
    fitting = tuple(entry for entry in usable if entry in (woman, man, third))  # one third value per way: a form has one box beside F and M
    if not fitting:
        raise Unfit(f"gender_or_sex: the list has no entry for this person in the way {woman.value}/{man.value} of the column")
    return fitting


def _keeps_working(value: str, context: Context) -> bool:
    """An employment status beside the other facts of the person on the sheet: with a job title or a salary the person works; in a home for
    old people and with a pension of old age the person is retired; without legal capacity the person has no work."""
    benefit = context.values.get("benefit_received")
    if any(fact in context.values for fact in common.WORK_FACTS):
        return not common.NOT_WORKING.search(value)
    if common.in_care_home(context) or benefit is not None and common.OLD_AGE_PENSION.search(benefit.value):
        return bool(common.RETIRED.search(value))
    return not common.without_capacity(context) or bool(common.NOT_WORKING.search(value))


def _works(context: Context) -> bool:
    """True if the sheet shows that the person works: a job title, a salary, or an employment status of a person with work."""
    status = context.values.get("employment_status")
    return any(fact in context.values for fact in common.WORK_FACTS) or status is not None and not common.NOT_WORKING.search(status.value)


# entity type -> the test of an entry of its list against the other facts of the person on the sheet (the lead's decision D21): a person
# who works is not without legal capacity and draws no pension of old age.
STATUS_RULES = {
    "employment_status": _keeps_working,
    "legal_capacity_status": lambda value, context: not (common.INCAPACITY.search(value) and _works(context)),
    "benefit_received": lambda value, context: not (common.OLD_AGE_PENSION.search(value) and _works(context)),
}


def _without_person(context: Context) -> bool:
    """True for a document type without a person: every phrase of a list says something about a person ("lives in", "travelled to"), so
    running text of such a document names the value alone (sheet reading of round 4: "mora na região Norte do país" and "viajou para o
    Chade" in a weather report)."""
    return bool(context.document_type) and taxonomy.DOCUMENT[context.document_type].no_person


def _alone(type_id: str, value: str, format: str) -> Made:
    """A value without a phrase around it. Unfit for a value that code finds only inside its carrier."""
    if taxonomy.ENTITY[type_id].match == "placed_occurrence" or len(value) < taxonomy.MIN_FREE_MATCH_LENGTH:
        raise Unfit(f"{type_id}: the value {value!r} needs a phrase about a person, and the document type has no person")
    return whole(value, format)


HOME_NATIONALITY_SHARE = 0.85  # the persons with the nationality of the country of the document, where the sheet says nothing about it
FOREIGNER_DOMAINS = frozenset({"immigration"})  # the documents of these domains are about foreigners as often as before: the list stays open


def _nationalities(context: Context, usable: tuple[Entry, ...]) -> tuple[Entry, ...]:
    """The nationalities that the person of the sheet can have (the lead's decision D20).
    - A document that only a national holds, a status or a role of a national, or a sheet that is the scan of a passport or of an identity
      card of the country (government.NATIONAL_SCANS, read by government.status_shown before the open list of FOREIGNER_DOMAINS is used):
      the nationality of the state of the document.
    - A document, a status or a role of a foreigner (government.status_shown): every other nationality. With the identity number of a
      country of origin on the sheet (government.origin_shown: a Chilean RUT, a Dutch BSN): the nationalities of that state only. On the
      visa page of a state of free movement: no nationality of another such state (government.needs_no_visa).
    - A sheet that says nothing: the nationality of the state for HOME_NATIONALITY_SHARE of the persons; the choice belongs to the person.
      The list of the pool is about 96% foreign, and in the dry run of round 4 the five passengers of a German ferry list (Christoph zum
      Felde, Frauke Detjen ...) were Ukrainian, Turkish, Luxembourgish, Belarusian and Finnish. Not in a document of the immigration
      office (FOREIGNER_DOMAINS): there the list stays open, and the zone of a visa still finds its foreigner (D31)."""
    home = tuple(entry for entry in usable if government.state_named(entry.value) == government.HOME_STATES[context.country])
    status = government.NATIONAL if any(held in context.values for held in taxonomy.CITIZEN_TYPES) else government.status_shown(context)[0]
    if status == government.NATIONAL:
        return home
    if status == government.FOREIGNER:
        origin = government.origin_shown(context)
        return tuple(entry for entry in usable if entry not in home and (origin is None or government.state_named(entry.value) == origin)
                     and not government.needs_no_visa(context, government.state_named(entry.value)))
    if context.domain in FOREIGNER_DOMAINS or not home:
        return usable
    return home if common.owned(context.person, "home nationality").random() < HOME_NATIONALITY_SHARE else usable


def _listed(type_id: str, rng: random.Random, context: Context) -> Made:
    """A value of a list with carriers: an entry that fits the sex and the age of the person and the other facts of the person on the sheet
    (ENTRY_AGES, ENTRY_SEXES, STATUS_RULES), under its field label or in one of its phrases. A further row of a column takes an entry with
    the format and a field label of the first row."""
    way, age = common.Way(rng, context, type_id), common.age_in_years(context)
    if age < _min_age(type_id, context.country):
        raise Unfit(f"{type_id}: not for a person of {age} years")
    usable = _usable(type_id, context.lang, context.country, context.person.sex, _structured(context))
    if not usable:
        raise LookupError(f"{type_id}: no entry for a person of sex {context.person.sex} on the layout {context.layout} in {context.lang} / {context.country}")
    if way.first is not None:
        usable = _like_first_row(type_id, context.lang, context.country, context.person.sex, way.first.format, way.first.cue, context.document_type,
                                 context.label_style, context.english_keys)
    usable = tuple(entry for entry in usable if _in_domain(type_id, entry.stratum, context.domain))
    if type_id == "school_class_or_year":
        usable = tuple(entry for entry in usable if 0 <= age - SCHOOL_AGES[context.country][entry.value] <= SCHOOL_YEARS)
    if type_id == "region_or_state":
        usable = _home_region(context, usable)
    if type_id in common.CONDITION_FIELDS:
        fits = common.of_the_patient(type_id, context)
        usable = tuple(entry for entry in usable if fits(entry.value))
    if type_id == "medication_name":
        usable = tuple(entry for entry in usable if common.drug_of_country(entry.value, context.country))
        if _structured(context) and "medication_dose" in taxonomy.MUST_HOLD.get(context.document_type, ()):
            # a form that always holds the dose (a prescription, a dispensing label) names a drug whose dose can stand in a field of its own
            usable = tuple(entry for entry in usable if contact.has_known_dose(entry.value))
    if type_id in ENTRY_AGES:
        usable = tuple(entry for entry in usable if _of_age(type_id, entry.value, age))
    if type_id == "tobacco_use":
        usable = tuple(entry for entry in usable if _smoked_since(entry.value, age))
    if type_id in ENTRY_SEXES:
        of_other_sex = ENTRY_SEXES[type_id]["M" if context.person.sex == "F" else "F"]
        usable = tuple(entry for entry in usable if not of_other_sex.search(entry.value))
    if type_id in STATUS_RULES:
        usable = tuple(entry for entry in usable if STATUS_RULES[type_id](entry.value, context))
    if type_id == "nationality_or_citizenship":
        usable = _nationalities(context, usable)
    if type_id == "occupation_or_job_title" and not common.has_work(context):
        raise Unfit("occupation_or_job_title: the sheet says that the person has no work (the employment status, a legal status without capacity, a home "
                    "for old people)")
    if type_id == "occupation_or_job_title" and way.first is not None and context.domain in common.ONE_ORGANISATION_DOMAINS:
        # the staff of one firm has jobs of one trade: a further row of a staff list takes a job of the stratum of the first row
        trades = {entry.stratum for entry in _found(type_id, context.lang, context.country) if entry.value == way.first.value}
        usable = tuple(entry for entry in usable if entry.stratum in trades)
    if not usable:
        raise Unfit(f"{type_id}: no entry for a person of {age} years that fits the home and the other health values of the person, the domain "
                    f"{context.domain!r} of the document and the first row of its column")
    generator = common.owned(context.person, type_id) if type_id in ONCE_TYPES else rng
    if type_id == "gender_or_sex":
        usable = _in_gender_style(way, context, _stated_sex(usable, generator))
    entry = generator.choice(usable)
    format = format_of(type_id, context, entry)
    if _structured(context):
        return _under(way, context, type_id, entry.value, _entry_labels(entry, context.lang, context.country), format, _english_entry_labels(entry))
    if _without_person(context):
        return way.styled(_alone(type_id, entry.value, format))
    phrases = _region_phrases(entry, context) if type_id == "region_or_state" else [phrase for phrase in entry.phrases if _fits(phrase.sex, context)]
    # a phrase with a word of another kind of document ("Patient, männlich" on the data page of a passport) is not used
    phrases = [phrase for phrase in phrases if common.fits_document(phrase.text[:phrase.start] + phrase.text[phrase.end:], context.document_type)]
    if not phrases:
        raise Unfit(f"{type_id}: every phrase of {entry.value!r} speaks of another kind of document than {context.document_type!r}")
    phrase = rng.choice(phrases)
    return way.styled(Made(phrase.text, phrase.start, phrase.end, format, phrase.cue))


def _kinds(type_id: str, text: str) -> frozenset[str]:
    """The kinds that a field label, a name or an entry of the entity type shows by its words (ORGANISATION_KINDS, ENTRY_KINDS)."""
    return frozenset(kind for kind, words in (ORGANISATION_KINDS | ENTRY_KINDS)[type_id].items() if words.search(text))


def _carries_kind(type_id: str, label: str, shown: frozenset[str]) -> bool:
    """True if a field label can stand over a name that shows these kinds: the name shows every kind that the label names; under an office
    label (OFFICE_LABELS) the name is a firm of a profession that uses the word; a label that names nothing carries every name."""
    named = _kinds(type_id, label)
    if named:
        return named <= shown
    offices = next((kinds for words, kinds in OFFICE_LABELS if words.search(label)), None) if type_id == "professional_firm_name" else None
    return offices is None or bool(offices & shown)


def _labels_of_kind(type_id: str, labels: tuple[str, ...], name: str, stratum: str) -> tuple[str, ...]:
    """The labels of a list that fit the kind of organisation that a listed name of this stratum is (_carries_kind), and among them those
    whose word stands in the name ("County: Cook County") when there is one."""
    shown = _kinds(type_id, name) or STRATUM_KINDS[type_id][stratum]
    labels = tuple(label for label in labels if _carries_kind(type_id, label, shown))
    words = name.casefold().split()
    return tuple(label for label in labels if label.casefold() in words) or labels


@functools.cache
def _name_labels(type_id: str, lang: str, country: str, name: str, stratum: str) -> tuple[str, ...]:
    """The field labels of a listed name of this stratum: those that fit the kind of organisation that the name is. Empty when no label of
    the type fits."""
    return _labels_of_kind(type_id, common.field_labels(type_id, lang, country), name, stratum)


@functools.cache
def _english_name_labels(type_id: str, name: str, stratum: str) -> tuple[str, ...]:
    """The labels in English of the field of a listed name (for a sheet of another language with English keys) that fit its kind of organisation."""
    return _labels_of_kind(type_id, common.english_labels(type_id), name, stratum)


@functools.cache
def _names_like_first_row(type_id: str, lang: str, country: str, format: str, label: str, document_type: str, style: str, english_keys: bool) -> tuple[Entry, ...]:
    """The names of a list that a further row of a column can take: those with the format of the first row that can stand under its label, as a
    sheet of this document type, label style and key language shows it."""
    return tuple(entry for entry in _found(type_id, lang, country) if _entry_format(type_id, country, lang, True, entry) == format
                 and label in _shown(tuple(carrying for carrying in _name_labels(type_id, lang, country, entry.value, entry.stratum) if _carries(carrying, entry.value)),
                                     _english_name_labels(type_id, entry.value, entry.stratum), lang, document_type, style, english_keys))


# What stands before the town in the name of a town hall, by language ("Ayuntamiento de Vic", "Comune di Asolo", "City of Gimli", "Mairie de
# Rouen", "Stadt Hameln"). Portuguese is not here: its link word follows the gender of the town (do Porto, da Guarda).
TOWN_LINKS = {"en": " of ", "de": " ", "es": " de ", "it": " di ", "fr": " de "}
TOWN_FIRST = frozenset({"en"})  # the languages whose town halls can start with the town: "Galway City Council"
ELIDING = "AEIOUYHÀÂÉÈÊÎÔaeiouyh"  # before such a letter the French "de" is "d'": the name is not built
# entity type -> the strata of its list whose organisations people of other towns and regions go to: such a name keeps its own town.
FAR_STRATA = {"school_or_university_name": ("higher",), "medical_facility_name": ("hospitals",), "care_or_custody_facility_name": ("custody",)}


@functools.cache
def _places_of(country: str) -> tuple[re.Pattern, dict[str, frozenset[str]], frozenset[str]]:
    """The places that the name of an organisation of a country can name: a pattern of the towns and regions of the place links (whole
    words, the longest name first), name -> the regions in which a place of that name lies (a region lies in itself), and the towns."""
    links, _, around = common._links(country)
    regions: dict[str, set[str]] = {}
    for (town, _), link in links.items():
        regions.setdefault(town, set()).add(link["region"])
        regions.setdefault(link["region"], set()).add(link["region"])
    for region, wider in around.items():
        for name in wider:
            regions.setdefault(name, set()).add(region)
    names = sorted(regions, key=len, reverse=True)
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, names)) + r")(?!\w)")
    return pattern, {name: frozenset(found) for name, found in regions.items()}, frozenset(town for town, _ in links)


@functools.cache
def _named_place(country: str, name: str) -> str | None:
    """The first town or region of the place links of the country that the name of an organisation names; None for a name without one."""
    named = _places_of(country)[0].search(name)
    return named[0] if named else None


def _town_hall_of(lang: str, home: common.Home, name: str, place: str) -> str | None:
    """The name of a town hall or a council with the town of the home in the place of its own town: every town has one. None where the
    name is not the kind word and the town alone ("Ayuntamiento de Sevilla", "Galway City Council"), where the language has no fixed link
    word (TOWN_LINKS), and for a town that needs another link (an article, an elision)."""
    town, link = home.place["city"], TOWN_LINKS.get(lang)
    if link is None or town.startswith(CITY_ARTICLES) or (lang == "fr" and town[0] in ELIDING):
        return None
    if lang in TOWN_FIRST and name.startswith(place + " "):
        return town + name[len(place):]
    return name[:-len(place)] + town if name.endswith(link + place) else None


def _at_home(context: Context, type_id: str, name: str, home: common.Home) -> str | None:
    """The name of an organisation as it stands beside the home of the person (common.home; the lead's decision D19; on the plan of round 3, 488 of 497
    organisations with a town in the name were of another town than the sheet: "Ayuntamiento de Sevilla" bills a property in Vic). A name
    that names no town and no region stays. A name with a place of the region of the home stays. A town hall of another town becomes the
    town hall of the home (_town_hall_of). Any other name of another place gives None: the organisation is not of this place."""
    place = _named_place(context.country, name)
    if place is None:
        return name
    _, regions, towns = _places_of(context.country)
    if home.area.region in regions[place] or place == home.place["city"]:
        return name
    is_town_hall = type_id == "public_body_name" and "council" in _kinds(type_id, name) and place in towns
    return _town_hall_of(context.lang, home, name, place) if is_town_hall and home.special != common.MILITARY_MAIL else None


def _listed_name(type_id: str, rng: random.Random, context: Context) -> Made:
    """A name of a list that is its own text: one of a stratum that fits the domain of the document (STRATUM_DOMAINS). On a field or cell layout
    its label fits the kind of organisation that the name is (_name_labels); a name without such a label is not taken there. A document about
    a vehicle, a home or a journey names no insurer of persons (THING_DOCUMENTS). A person under 17
    has no university, a person under 18 no home for old people and no prison. A further row of a column takes a name with the format and
    under the label of the first row. On a bank message the name stands in capitals (_on_message)."""
    way, entries, age = common.Way(rng, context, type_id), _entries(type_id, context.lang, context.country), common.age_in_years(context)
    if age < _min_age(type_id, context.country):
        raise Unfit(f"{type_id}: not for a person of {age} years")
    if way.first is not None:
        entries = _names_like_first_row(type_id, context.lang, context.country, way.first.format, way.first.cue, context.document_type, context.label_style, context.english_keys)
    entries = tuple(entry for entry in entries if _in_domain(type_id, entry.stratum, context.domain) and _in_document(type_id, entry.stratum, context))
    if type_id == "bank_or_insurer_name" and THING_DOCUMENTS.search(context.document_type):
        entries = tuple(entry for entry in entries if not _kinds(type_id, entry.value) & PERSON_INSURERS)
    if type_id == "school_or_university_name" and age < HIGHER_EDUCATION:
        entries = tuple(entry for entry in entries if entry.stratum != HIGHER_STRATUM)
    if type_id == "care_or_custody_facility_name" and (age < common.CARE_HOME_AGE or _works(context)):
        # a home for old people is the home of an old person without work (pilot 3: maternity leave and a home for the elderly at 47)
        entries = tuple(entry for entry in entries if not common.CARE_HOME.search(entry.value))
    if _structured(context):
        entries = tuple(entry for entry in entries if _name_labels(type_id, context.lang, context.country, entry.value, entry.stratum))
    # the name beside the home of the person; None for a name of another place. A university, a hospital and a prison serve more than one town.
    home = common.home(context)
    at_home = {entry: entry.value if entry.stratum in FAR_STRATA.get(type_id, ()) else _at_home(context, type_id, entry.value, home) for entry in entries}
    entries = tuple(entry for entry in entries if at_home[entry] is not None)
    if not entries:
        raise Unfit(f"{type_id}: no name for this person that fits the domain {context.domain!r} of the document, the region of the home and the first "
                    "row of its column")
    entry = rng.choice(entries)
    name, format = at_home[entry], format_of(type_id, context, entry)
    if not _structured(context):
        return _on_message(way.styled(whole(name, format)), context)
    return _on_message(_under(way, context, type_id, name, _name_labels(type_id, context.lang, context.country, entry.value, entry.stratum), format,
                              _english_name_labels(type_id, entry.value, entry.stratum)), context)


def _labelled(type_id: str, lang: str, country: str) -> bool:
    """True if the files hold the field labels of every entry of a placed list, in the language of the document and in English (the keys of
    a file with English keys). A list that is newer than the label run of the builder (wide_pools, list "field_labels") has none."""
    keys = {entry.labels for entry in _found(type_id, lang, country)} - {""} - set(COUNTRY_LABELS)
    return all(keys <= set(_lists(language)[FIELD_LABELS]["labels"]) for language in (lang, common.ENGLISH))


def _type_labelled(type_id: str, lang: str, country: str) -> bool:
    """True if the entity type has field labels of its own for a document of this country and language (common.field_labels): a type that is
    newer than the label run of the builder has none."""
    try:
        return bool(common.field_labels(type_id, lang, country))
    except KeyError:
        return False


def _serves_listed(type_id: str) -> Serves:
    """Where a placed list serves: its entries have their field labels, and every person has an entry on every layout."""
    @functools.cache
    def serves(country: str, lang: str) -> bool:
        return (in_language(country, lang) and _labelled(type_id, lang, country)
                and all(_usable(type_id, lang, country, sex, structured) for sex in "FM" for structured in (True, False)))
    return serves


def _serves_member(type_id: str, *list_ids: str) -> Serves:
    """Where a maker serves that takes names or terms of these lists and puts them under the field labels of its own entity type: each list
    has entries, and the type has its field labels."""
    @functools.cache
    def serves(country: str, lang: str) -> bool:
        return in_language(country, lang) and all(_found(list_id, lang, country) for list_id in list_ids) and _type_labelled(type_id, lang, country)
    return serves


def _serves_names(*type_ids: str) -> Serves:
    """Where a maker that draws from these lists serves: each list has entries."""
    @functools.cache
    def serves(country: str, lang: str) -> bool:
        return in_language(country, lang) and all(_found(type_id, lang, country) for type_id in type_ids)
    return serves


# What a listed value reads from the sheet (after=): a health value the other health values of the person and the dose, the employment status
# the job title and the salary, the job title the employment status.
_STATUS_READS = {type_id: common.AGREEMENT_READS[type_id] for type_id in (
    "employment_status", "occupation_or_job_title", "legal_capacity_status", "benefit_received", "care_or_custody_facility_name", "nationality_or_citizenship")}
LISTED_READS = common.HEALTH_READS | _STATUS_READS
for _type_id in LISTED_PLACED_TYPES:
    _read = LISTED_READS.get(_type_id, ())
    maker(_type_id, serves=_serves_listed(_type_id), after=_read)(functools.partial(_listed, _type_id))
for _type_id in LISTED_NAME_TYPES:
    maker(_type_id, serves=_serves_names(_type_id), after=LISTED_READS.get(_type_id, ()))(functools.partial(_listed_name, _type_id))


# ---- names of the person ----

def _on_message(made: Made, context: Context) -> Made:
    """A name as a bank message writes it (BANK_MESSAGES): in capitals without accents. On every other document the value as it is."""
    if context.document_type not in BANK_MESSAGES:
        return made
    value = common.latin(made.value).upper()
    return dataclasses.replace(made, text=made.text[:made.start] + value + made.text[made.end:], end=made.start + len(value))


def _has_particle(family: str) -> bool:
    return family[0].islower() or " " in family and any(part[0].islower() for part in family.split())


def _another(rng: random.Random, names: list[str], *taken: str) -> str:
    """A name of the pool that is not one of the taken names."""
    return rng.choice([name for name in names if name not in taken])


def _middle_name(context: Context) -> str:
    """The middle name of the person: a given name of the pool, the same at every call for the person."""
    person = context.person
    return _another(common.owned(person, "middle_name"), context.pools["given_female" if person.sex == "F" else "given_male"], person.given)


@maker("person_full_name", serves=in_language)
def person_full_name(rng: random.Random, context: Context) -> Made:
    """Given name and surname of the person; in English sometimes with the middle initial."""
    way, person = common.Way(rng, context, "person_full_name"), context.person
    if context.lang == "en" and way.takes("with middle initial (en)", MIDDLE_INITIAL_SHARE):
        return _plain(way, context, "person_full_name", f"{person.given} {_middle_name(context)[0]}. {person.family}", "with middle initial (en)")
    if _has_particle(person.family):
        format = "with particle"
    elif context.lang in ("es", "pt") and " " in person.family:
        format = "double surname (es, pt)"
    else:
        format = "given name + surname"
    return _plain(way, context, "person_full_name", f"{person.given} {person.family}", _brought(way, format))


@maker("person_given_name", serves=in_language)
def person_given_name(rng: random.Random, context: Context) -> Made:
    way, given = common.Way(rng, context, "person_given_name"), context.person.given
    if "-" in given:
        format = "double given name"
    elif " " in given:
        format = "two given names (es, pt)" if context.lang in ("es", "pt") else "double given name"
    else:
        format = "one given name"
    return _plain(way, context, "person_given_name", given, _brought(way, format), "given")


@maker("person_family_name", serves=in_language)
def person_family_name(rng: random.Random, context: Context) -> Made:
    """The surname of the person: alone, in upper case, or after a title in running text. A person under 16 gets no title: Unfit when the
    surname is too short to stand alone."""
    way, family = common.Way(rng, context, "person_family_name"), context.person.family
    if context.document_type in BANK_MESSAGES:
        return _on_message(_plain(way, context, "person_family_name", family, "upper case", "family"), context)
    if way.first is None and _has_particle(family):
        return _plain(way, context, "person_family_name", family, "surname with particle", "family")
    if way.takes("upper case", UPPER_CASE_SHARE):
        return _plain(way, context, "person_family_name", family.upper(), "upper case", "family")
    if _structured(context):
        return _under(way, context, "person_family_name", family, _type_labels("person_family_name", context), _brought(way, "surname alone"))
    short, child = len(family) < taxonomy.MIN_FREE_MATCH_LENGTH, common.age_in_years(context) < common.TITLE_AGE
    if short or not child and rng.random() < 0.6:  # a short surname needs the phrase
        return _in_phrase(way, context, "family", family, "surname after a title")
    return way.styled(whole(family, "surname alone"))


@maker("person_middle_name", serves=in_language)
def person_middle_name(rng: random.Random, context: Context) -> Made:
    way, name = common.Way(rng, context, "person_middle_name"), _middle_name(context)
    if not _structured(context):
        return _in_phrase(way, context, "middle", name, "middle name")
    labels, english = _type_labels("person_middle_name", context), common.english_labels("person_middle_name")
    if way.takes("middle initial in a form field", INITIAL_ONLY_SHARE):
        return _under(way, context, "person_middle_name", f"{name[0]}.", tuple(filter(INITIAL_LABEL.search, labels)), "middle initial in a form field",
                      tuple(filter(INITIAL_LABEL.search, english)))
    return _under(way, context, "person_middle_name", name, tuple(label for label in labels if not INITIAL_LABEL.search(label)), "middle name",
                  tuple(label for label in english if not INITIAL_LABEL.search(label)))


@maker("person_former_name", serves=in_language)
def person_former_name(rng: random.Random, context: Context) -> Made:
    """The birth surname of the person, or the maiden name of the mother under its own label. Both are the same at every call for the person.
    A person under 18 has no other surname than the one of the birth (Unfit)."""
    way, person, surnames = common.Way(rng, context, "person_former_name"), context.person, context.pools["surname"]
    name = _another(common.owned(person, "former_name"), surnames, person.family)
    if way.takes("mother's maiden name", MOTHER_SHARE):
        of_mother = _another(common.owned(person, "mother_maiden_name"), surnames, person.family, name)
        return _under(way, context, "person_former_name", of_mother, (MOTHER_MAIDEN_NAME[context.lang],), "mother's maiden name",
                      (MOTHER_MAIDEN_NAME[common.ENGLISH],))
    if common.age_in_years(context) < common.ADULT_AGE:  # sheet reading of round 4: "Cognome alla nascita: Del Grande" for a boy of 5 named Amato
        raise Unfit("person_former_name: a person under 18 has the surname of the birth")
    if _structured(context):
        return _under(way, context, "person_former_name", name, _type_labels("person_former_name", context), FORM_FIELD)
    made = _in_phrase(way, context, "former", name, "birth name")
    return dataclasses.replace(made, format="German form") if made.text.startswith("geb.") else made


@maker("person_alias_nickname", serves=_serves_listed("person_alias_nickname"))
def person_alias_nickname(rng: random.Random, context: Context) -> Made:
    """The nickname of the person, in a phrase or under a field label: the cue shows that the name is a nickname."""
    made = _listed("person_alias_nickname", rng, context)
    return dataclasses.replace(made, format="French form") if context.lang == "fr" and made.text.startswith(("dit ", "dite ")) else made


# ---- addresses and places ----

def _town_line(way: common.Way, context: Context, home: common.Home) -> str:
    """Postal code and town of a home in the order of the country. Where a country writes it in two ways, the person owns the way on a first row."""
    country, city, region, postcode = context.country, home.place["city"], home.place["region"], home.postcode
    owner = common.owned(context.person, "town_line_way")
    if home.special == common.MILITARY_MAIL:
        return f"{city} {region} {postcode}"
    if country in ("US", "CA", "AU") and region:
        return f"{city}, {region} {postcode}"
    if country in ENGLISH_ADDRESS:
        return way.pick(TOWN_LINES, rng=owner).format(city=city, postcode=postcode)
    if country == "QC" and region:
        return f"{city} ({region}) {postcode}"
    if country == "IT":
        return f"{postcode} {city}" + (f" ({region})" if region else "")
    if country == "BR":
        return f"{city} - {region}, {postcode}" if region else f"{city}, {postcode}"
    if country in ("MX", "CO") and region:
        with_state = way.pick(STATE_IN_TOWN_LINE, rng=owner) == STATE_IN_TOWN_LINE[0]
        town = f"C.P. {postcode} {city}" if country == "MX" else city
        return f"{town}, {region}" if with_state else town
    return f"C.P. {postcode} {city}" if country == "MX" else city if country == "CO" else f"{postcode} {city}"


def _town_form(way: common.Way, context: Context, home: common.Home) -> str:
    """The form without a postal code that a full address takes (STREET_AND_TOWN, or one of UNIT_FORMS for an English home with a unit), or ""
    for the layout of the country. Never for a home of a special form, and never beside a town, a street line or a unit value of the same
    person on the sheet: the town stands once, inside the address or in its own field, and the street is written in one way. A further row
    of a column takes the form of the first row."""
    if home.special or any(part in context.values for part in PARTS_OF_A_FULL_ADDRESS):
        return ""
    forms = (STREET_AND_TOWN, *(UNIT_FORMS if context.country in ENGLISH_ADDRESS and home.unit else ()))
    if way.first is not None:
        return way.first.format if way.first.format in forms else ""
    owner = common.owned(context.person, "town_form")  # the person owns the form: two calls for one person give one address
    return owner.choice(forms) if owner.random() < TOWN_FORM_SHARE.get(context.lang, OTHER_TOWN_FORM_SHARE) else ""


def _abbreviated(street: str, dot: str) -> str:
    """A street name with its last word abbreviated (Oak Avenue -> Oak Ave.), where that word has a usual short form."""
    head, _, last = street.rpartition(" ")
    return f"{head} {STREET_ABBREVIATIONS[last]}{dot}" if head and last in STREET_ABBREVIATIONS else street


def _street_and_town(way: common.Way, context: Context, home: common.Home, form: str) -> str:
    """The home address as one string of street and town without the postal code, in one of the forms of _town_form. The unit is the unit
    of the home."""
    town, unit = home.place["city"], home.unit.removeprefix(", ")
    line = common.street_line(way, context, home, home.shows_unit)  # every row of a column makes the choice of the street line, also a form that has one way
    if form == STREET_AND_TOWN:
        return f"{line}, {town}"
    if form == UNIT_FIRST:
        return f"{unit}, {home.number} {home.street}, {town}"
    if form == UNIT_SLASH:
        return f"{unit.rpartition(' ')[2]}/{home.number} {home.street}, {town}"
    if form == UNIT_AFTER:
        return f"{home.number} {_abbreviated(home.street, '.')}, {unit}, {town}"
    return f"{unit} · {home.number} {_abbreviated(home.street, '')} · {town}"


@maker("postal_address_full", serves=in_language, after=common.AGREEMENT_READS["postal_address_full"])
def postal_address_full(rng: random.Random, context: Context) -> Made:
    """The home address in one string, in the layout of the country, or as street and town without the postal code (_town_form). A landmark
    address and a rural address of Brazil name no town."""
    common.one_postal_address("postal_address_full", context)
    way, home = common.Way(rng, context, "postal_address_full"), common.home(context)
    form = _town_form(way, context, home)
    if form:
        return _plain(way, context, "postal_address_full", _street_and_town(way, context, home, form), form)
    line, town = common.street_line(way, context, home, home.shows_unit), _town_line(way, context, home)
    format = home.special or _format("postal_address_full", context, context.country, "standard layout")
    return _plain(way, context, "postal_address_full", line if home.special in common.NO_TOWN_LINE else f"{line}, {town}", _brought(way, format))


@maker("street_address_line", serves=in_language, after=("po_box",))
def street_address_line(rng: random.Random, context: Context) -> Made:
    """The street line of the home address. In running text also the street name alone, or the corner with another street. A home of a special
    form (a house name, a rural route) has no line of street and number."""
    common.one_postal_address("street_address_line", context)
    way, home, roll = common.Way(rng, context, "street_address_line"), common.home(context), rng.random()
    if home.special:
        raise Unfit(f"street_address_line: the home of the person has no line of street and number ({home.special})")
    if not _structured(context) and roll < 0.15:
        return way.styled(whole(home.street, "street name alone in prose"))
    if not _structured(context) and roll < 0.2 and context.lang in INTERSECTIONS:
        other = _another(rng, context.pools["street"], home.street)
        return way.styled(whole(rng.choice(INTERSECTIONS[context.lang]).format(a=home.street, b=other), "intersection"))
    if not home.number:
        format = "without number"
    elif context.country == "CO":
        format = "Colombian grid form"
    elif context.country in NUMBER_FIRST:
        format = _format("street_address_line", context, "number first (FR, GB, US, CA, AU, IE)", "number first")
    else:
        format = _format("street_address_line", context, "number last (DE, AT, CH, ES, IT, PT, BR, MX, AR, CO)", "number last")
    return _plain(way, context, "street_address_line", common.street_line(way, context, home, home.shows_unit), _brought(way, format))


@maker("postal_address_other_country", serves=_serves_names("postal_address_other_country"))
def postal_address_other_country(rng: random.Random, context: Context) -> Made:
    way, entries = common.Way(rng, context, "postal_address_other_country"), _entries("postal_address_other_country", context.lang, context.country)
    if way.first is not None:
        entries = tuple(entry for entry in entries if format_of("postal_address_other_country", context, entry) == way.first.format)
    if not entries:
        raise Unfit("postal_address_other_country: no address of the list has the format of the first row of its column")
    entry = rng.choice(entries)
    address = entry.value.replace("{n}", str(rng.randint(1, 180)))
    return _plain(way, context, "postal_address_other_country", address, format_of("postal_address_other_country", context, entry))


def _cued_postcode(way: common.Way, type_id: str, context: Context, code: str, format: str) -> Made:
    """A postal code under its field label, or after a cue word in running text ("ZIP code 43215")."""
    if _structured(context):
        made = _under(way, context, type_id, code, _type_labels(type_id, context), format)
    else:
        cue = _cue_word(way.rng, type_id, context)
        made = way.styled(inside(f"{cue} {code}", code, format, cue))
    return dataclasses.replace(made, format="with C.P.") if context.country == "MX" and made.cue == "C.P." else made


def _digit_postcode(way: common.Way, type_id: str, context: Context, home: common.Home) -> Made:
    """A postal code of digits only (placed): plain, with a country prefix, or before its town or after its state."""
    country, code, place = context.country, home.postcode, home.place
    if country == "US" and way.takes("ZIP+4", ZIP_PLUS_4_SHARE):
        return _cued_postcode(way, type_id, context, f"{code}-{common.random_digits(common.owned(context.person, 'zip_plus_4'), 4)}", "ZIP+4")
    if country in POSTCODE_PREFIX and way.takes("with country prefix", POSTCODE_PREFIX[country][1]):
        return _cued_postcode(way, type_id, context, POSTCODE_PREFIX[country][0] + code, "with country prefix")
    # with the town or the state, which is the cue: that part is left to the annotator pass (a town is LOCATION; the code of an Italian
    # province after its town and an Australian state stand in the region slot of the address: REGION_OR_COUNTRY, item S12 of batch 5)
    if not _structured(context) and way.rng.random() < 0.25:
        if country == "FR":
            return way.styled(inside(f"{code} {place['city']}", code, "with its town (the town is LOCATION)", place["city"]))
        if country == "IT" and place["region"]:
            format = "with its town (the town is LOCATION, the province code is REGION_OR_COUNTRY)"
            return way.styled(inside(f"{code} {place['city']} {place['region']}", code, format, place["city"]))
        if country == "AU" and place["region"]:
            return way.styled(inside(f"{place['region']} {code}", code, "after the state (the state is REGION_OR_COUNTRY)", place["region"]))
    return _cued_postcode(way, type_id, context, code, f"{len(code)} digits")


def _argentine_postcode(way: common.Way, code: str) -> tuple[str, str]:
    """An Argentine postal code and its format. The old form is the four digits of the new one: a further row of a column of old codes is cut to
    them. Unfit for an old code in a column of new codes: its letters are not known."""
    old = len(code) == 4
    if way.first is not None and (way.first.format == OLD_ARGENTINE_CODE) != old:
        if old:
            raise Unfit(f"postal_code_ar: the old code {code} has no form with letters, as the first row of its column has")
        return code[1:5], OLD_ARGENTINE_CODE
    return code, OLD_ARGENTINE_CODE if old else "CPA, letter + 4 digits + 3 letters"


@maker(*POSTAL_CODE_TYPES, serves=in_language)
def postal_code(rng: random.Random, context: Context) -> Made:
    """The postal code of the home address: a real code of the place pool. One maker for every country: the country decides the type."""
    type_id = next(type_id for type_id in POSTAL_CODE_TYPES if context.country in taxonomy.ENTITY[type_id].countries)
    way, home, country = common.Way(rng, context, type_id), common.home(context), context.country
    code = home.postcode
    if country == "GB":
        outward = code.split()[0]
        format = _brought(way, "London form" if outward[-1].isalpha() else "short outward" if len(outward) == 2 else "outward + inward")
    elif country == "IE":
        format = _brought(way, "special key" if code.startswith("D6W") else "routing key + unique part" if code.startswith("D") else "non-Dublin")
    elif country in ("CA", "QC"):
        format = _brought(way, "Ottawa" if code.startswith(("K1", "K2")) else "letter-digit-letter digit-letter-digit")
    elif country == "AR":
        code, format = _argentine_postcode(way, code)
        if format == OLD_ARGENTINE_CODE:
            return _cued_postcode(way, type_id, context, code, format)
    elif country == "PT":
        format = "4 + 3 digits"
    elif country == "BR":
        code, format = (code.replace("-", ""), "without hyphen") if way.takes("without hyphen", NO_HYPHEN_SHARE) else (code, "5 + 3 digits")
    else:
        return _digit_postcode(way, type_id, context, home)
    return _plain(way, context, type_id, code, format)


@maker("city", serves=in_language)
def city(rng: random.Random, context: Context) -> Made:
    """The town of the home address. Military mail names a post office, not a town."""
    way, home = common.Way(rng, context, "city"), common.home(context)
    if home.special == common.MILITARY_MAIL:
        raise Unfit("city: the home of the person is a military post office, which has no town")
    name = home.place["city"]
    if "-" in name or name.startswith(CITY_ARTICLES):
        format = "with article or hyphen"
    else:
        format = "two words" if " " in name else "plain"
    return _plain(way, context, "city", name, _brought(way, format), "city")


def _under_head_word(name: str, labels: tuple[str, ...]) -> str:
    """A district as it stands under a field label of its level: without its head word when a label of the level is that word ("Landkreis
    Göttingen" under "Landkreis" or "Kreis" is "Göttingen"; "Cook County" stays). The value is the name alone, with its own article and
    without the preposition of the link ("Provincia: L'Aquila", not "dell'Aquila")."""
    head = next((label for label in labels if name.casefold().startswith(label.casefold() + " ")), None)
    if head is None:
        return name
    rest = name[len(head) + 1:]
    with_article = next((article + rest[len(link):] for link, article in ITALIAN_ARTICLE_LINKS.items() if rest.startswith(link)), None)
    link = next((link for link in HEAD_WORD_LINKS if rest.startswith(link)), "")
    return with_article or rest[len(link):]


@functools.cache
def _region_level(lang: str, country: str) -> dict[str, Entry]:
    """The units below the first level that a form of the country names as the region of a home, by name: the stratum of the list of
    district_or_county (decision S05)."""
    return {entry.value: entry for entry in _found("district_or_county", lang, country) if entry.stratum == REGION_LEVEL_STRATUM}


def _in_region_level(way: common.Way, context: Context, entry: Entry) -> Made:
    """A unit of the region level in running text: in a phrase of its entry that says where the person lives ("vit dans l'[Ain]"), else as its
    own text. Unfit for a short name without such a phrase."""
    phrases = [] if _without_person(context) else [phrase for phrase in _home_phrases(entry, context) if common.fits_document(
        phrase.text[:phrase.start] + phrase.text[phrase.end:], context.document_type)]
    if phrases:
        phrase = way.rng.choice(phrases)
        return way.styled(Made(phrase.text, phrase.start, phrase.end, REGION_LEVEL, phrase.cue))
    if len(entry.value) < taxonomy.MIN_FREE_MATCH_LENGTH:
        raise Unfit(f"district_or_county: the name {entry.value!r} is too short to stand alone, and no phrase of its entry fits the person and the document")
    return way.styled(whole(entry.value, REGION_LEVEL))


@maker("district_or_county", serves=in_language)
def district_or_county(rng: random.Random, context: Context) -> Made:
    """A district of the home of the person, never a district of another town: the unit below the first level that forms name as its region
    (common.Area.region when the list of region_or_state does not hold it: a département, a county of England, a province of Spain), its
    county or its one quarter (common.Area.county, common.Home.quarter). Under a field label the label names the level (DISTRICT_LABELS) and
    the name stands without the head word that the label gives. A further row of a column takes the level of the first row. Unfit for a home
    without a district of any level."""
    way, home = common.Way(rng, context, "district_or_county"), common.home(context)
    below = _region_level(context.lang, context.country).get(home.area.region)
    names = {level: name for level, name in ((REGION_LEVEL, below.value if below else ""), (COUNTY, home.area.county), (QUARTER, home.quarter)) if name}
    if not names:
        raise Unfit("district_or_county: the home of the person has no district below the first-level region, no county and no quarter")
    level = way.pick(tuple(names), [DISTRICT_WEIGHTS[level] for level in names])
    named = DISTRICT_FORMAT_LEVELS.get(context.country) == level
    format = _format("district_or_county", context, context.country, level) if named else level
    if _structured(context):
        labels = DISTRICT_LABELS[context.country][level]
        return _under(way, context, "district_or_county", _under_head_word(names[level], labels), labels, format, ENGLISH_DISTRICT_LABELS[level])
    return _in_region_level(way, context, below) if level == REGION_LEVEL else way.styled(whole(names[level], format))


@maker(CODE_TYPE, serves=in_language)
def region_or_country_code(rng: random.Random, context: Context) -> Made:
    """The letter code of the first-level region of the home (OH, VD, SP: where forms of the country write such codes) or the ISO code of
    the country of the document, under a region or a country field label. Never in running text (Unfit): there a code stands inside an
    address, which is one STREET_ADDRESS span, or is not written. This maker makes no code of a unit below the first level (the province
    of an Italian home: RM; a territory of the United States: PR). The code of an Italian province stands in the region slot of an address
    (makers/contact.py) and has the class of the slot there, REGION_OR_COUNTRY (item S12 of batch 5). The list holds these codes for the
    place links, which read the region of a place from them."""
    if not _structured(context):
        raise Unfit(f"{CODE_TYPE}: a code of a region or a country stands under a field label, never in running text")
    way, lies = common.Way(rng, context, CODE_TYPE), common.home(context).area
    first_level = context.country in REGION_CODE_LABELS and gazetteer.region_of(lies.region, context.country)
    code = common.first_level_code(context.country, lies) if first_level else ""
    of_region = [entry for entry in _found(CODE_TYPE, context.lang, context.country) if entry.stratum == CODES_STRATUM and entry.value == code]
    named = way.pick((REGION_CODE, ISO_CODE), (1 - ISO_CODE_SHARE, ISO_CODE_SHARE)) if of_region else way.pick((ISO_CODE,))
    if named == ISO_CODE:
        return _under(way, context, CODE_TYPE, common.COUNTRY_NAMES[context.country][1], _labels("country", context.lang, context.country), ISO_CODE,
                      tuple(_lists(common.ENGLISH)[FIELD_LABELS]["labels"]["country"]))
    return _under(way, context, CODE_TYPE, code, REGION_CODE_LABELS[context.country], format_of(CODE_TYPE, context, of_region[0]),
                  ENGLISH_COUNTRY_LABELS["region_or_state"])


@functools.cache
def _visits(lang: str, country: str, sex: str) -> tuple[Phrase, ...]:
    """The phrases of the country list about a stay or a journey in another country than the country of the document, for a person of this sex."""
    home = common.COUNTRY_NAMES[country][0]
    return tuple(phrase for entry in _found("country", lang, country) if entry.value != home
                 for phrase in entry.phrases if phrase.sex in (ANY, sex) and VISIT_PHRASE.search(phrase.cue))


@maker("country", serves=in_language)
def country(rng: random.Random, context: Context) -> Made:
    """The country in which the person lives: the country of the document, by its name (its ISO code under a field label is a value of
    CODE_TYPE; only a file whose syntax asks for the two letters of the code holds them in place of the name: TWO_LETTER_COUNTRY_FILES). In
    running text also another country, in a phrase of the list about a stay or a journey: no other phrase names a country in which the person
    does not live. Running text of a document type without a person names the country of the document alone (_without_person)."""
    way, name = common.Way(rng, context, "country"), common.COUNTRY_NAMES[context.country][0]
    if _structured(context):
        value, format = name, COUNTRY_NAME
        if context.document_type in TWO_LETTER_COUNTRY_FILES:
            value, format = registry_finance.ISO_CODES.get(context.country, context.country), FILE_COUNTRY_CODE
        return _under(way, context, "country", value, _labels("country", context.lang, context.country), format,
                      tuple(_lists(common.ENGLISH)[FIELD_LABELS]["labels"]["country"]))
    if _without_person(context):
        return way.styled(_alone("country", name, COUNTRY_NAME))
    visits = _visits(context.lang, context.country, context.person.sex)
    if visits and rng.random() < OTHER_COUNTRY_SHARE:
        phrase = rng.choice(visits)
        return way.styled(Made(phrase.text, phrase.start, phrase.end, COUNTRY_NAME, phrase.cue))
    made = inside(rng.choice(RESIDENCE_PHRASES[context.country]).replace("{v}", name), name, COUNTRY_NAME)
    return way.styled(dataclasses.replace(made, cue=cue_of(made.text, made.start, made.end)))


@maker("place_of_birth", serves=in_language)
def place_of_birth(rng: random.Random, context: Context) -> Made:
    """The birth place of the person, so that it agrees with the numbers that encode it."""
    way, name = common.Way(rng, context, "place_of_birth"), context.person.birth_place["city"]
    format = _format("place_of_birth", context, context.lang, "place of birth")
    if _structured(context) or context.lang == "fr" and name.startswith(FRENCH_CONTRACTING_ARTICLES):
        return _under(way, context, "place_of_birth", name, _type_labels("place_of_birth", context), format)
    return _in_phrase(way, context, "birth", name, format)


# ---- organisations and networks ----

def _company_format(context: Context, name: str) -> str:
    with_legal_form = any(word.strip(",") in LEGAL_FORMS for word in name.split())
    return _format("company_name", context, context.lang, "with legal form") if with_legal_form else "plain name"


@maker("company_name", serves=in_language)
def company_name(rng: random.Random, context: Context) -> Made:
    """A company of the pool that fits the domain of the document (common.companies_for: never the practice or the shop that holds the name
    of its owner) and the region of the home. A further row of a column takes a company whose name has the format of the first row."""
    way = common.Way(rng, context, "company_name")
    names = [name for name in common.companies_for(context) if len(name) >= taxonomy.MIN_FREE_MATCH_LENGTH]
    if way.first is not None:
        names = [name for name in names if _company_format(context, name) == way.first.format]
    home = common.home(context)
    names = [name for name in names if _at_home(context, "company_name", name, home) is not None]  # no firm with the town of another region in its name
    if not names:
        raise Unfit(f"company_name: no company of the pool fits the domain {context.domain!r} of the document, the region of the home and the first row "
                    "of its column")
    name = rng.choice(names)
    return _on_message(_plain(way, context, "company_name", name, _company_format(context, name)), context)


def _of_member(context: Context, names: dict[str, list[str]]) -> tuple[str, str, str] | None:
    """The kind, the name and the membership type of the party or the union of which the sheet says that the person is a member. None without
    a membership. Unfit when the membership names no party and no union of the list ("socialiste", "union dues"): a second name beside it would
    not be the organisation of the member."""
    for kind, type_id in MEMBERSHIP_TYPES.items():
        if type_id in context.values:
            stated = context.values[type_id].value
            if stated not in names[kind]:
                raise Unfit(f"union_or_party_name: the membership {stated!r} of the person names no {kind} of the list")
            return kind, stated, type_id
    return None


@maker("union_or_party_name", serves=_serves_names(*MEMBERSHIP_TYPES.values()), after=tuple(MEMBERSHIP_TYPES.values()))
def union_or_party_name(rng: random.Random, context: Context) -> Made:
    """A real party or union of the country: the same names that the membership types use. A column holds one kind. In the data of a member (the
    sheet holds a membership of the person) the name is the party or the union of that membership and its class is POLITICAL_OR_UNION (rule 5
    of the taxonomy); without a membership it is an organisation (ORGANIZATION), in a document of a domain that names such an organisation."""
    way = common.Way(rng, context, "union_or_party_name")
    names = {kind: [entry.value for entry in _entries(type_id, context.lang, context.country) if entry.stratum == stratum]
             for (kind, type_id), stratum in zip(MEMBERSHIP_TYPES.items(), ("parties", "unions"), strict=True)}
    member = _of_member(context, names)
    if member is None and context.domain and context.domain not in UNION_OR_PARTY_DOMAINS:
        raise Unfit(f"union_or_party_name: a document of the domain {context.domain} names no party and no union as an organisation")
    kind = way.pick((member[0],) if member else tuple(names), None if member else [len(of_kind) for of_kind in names.values()])
    name = member[1] if member else rng.choice(names[kind])
    format = _format("union_or_party_name", context, context.lang, "union or party")
    if _structured(context):
        other = KIND_WORDS["union" if kind == "party" else "party"]
        labels, english = (tuple(label for label in found if KIND_WORDS[kind].search(label) or not other.search(label))
                           for found in (_type_labels("union_or_party_name", context), common.english_labels("union_or_party_name")))
        made = _under(way, context, "union_or_party_name", name, labels, format, english)
    else:
        made = _plain(way, context, "union_or_party_name", name, format, kind)
    if member is None:
        return made
    return dataclasses.replace(made, parts=(Part(made.start, made.end, taxonomy.ENTITY[member[2]].label_class, member[2]),))


def _member_age(type_id: str, context: Context) -> None:
    """Unfit for a person who is too young for the entity type (MIN_AGES)."""
    age = common.age_in_years(context)
    if age < MIN_AGES[type_id]:
        raise Unfit(f"{type_id}: not for a person of {age} years")


@maker("self_help_group_membership", serves=_serves_member("self_help_group_membership", "self_help_group_membership"))
def self_help_group_membership(rng: random.Random, context: Context) -> Made:
    """A real self-help group of the country for people with an alcohol, a drug or a tobacco problem, as the group of which the person is a
    member. The membership rule of the taxonomy (M09): the group is the span, with the class SUBSTANCE_USE. In running text the name stands in a
    membership phrase (CARRIERS), on a field or cell layout under a field label of the entity type."""
    way = common.Way(rng, context, "self_help_group_membership")
    _member_age("self_help_group_membership", context)
    entry = rng.choice(_entries("self_help_group_membership", context.lang, context.country))
    format = format_of("self_help_group_membership", context, entry)
    if _structured(context):
        return _under(way, context, "self_help_group_membership", entry.value, _type_labels("self_help_group_membership", context), format)
    return _in_phrase(way, context, "self_help_group", entry.value, format)


@maker("religious_membership", serves=_serves_member("religious_membership", "religious_community_name"))
def religious_membership(rng: random.Random, context: Context) -> Made:
    """A religious community of the list of religious_community_name, as the body of which the person is a member. The membership rule of the
    taxonomy (M09): the body is the span, with the class RELIGION. The community is one of the region of the home (_at_home). In running text
    the name stands in a membership phrase (CARRIERS); on a field or cell layout it stands under a field label of the entity type that fits
    the kind of community (a mosque under no label "Parish": _labels_of_kind)."""
    way = common.Way(rng, context, "religious_membership")
    _member_age("religious_membership", context)
    home = common.home(context)
    at_home = {entry: _at_home(context, "religious_community_name", entry.value, home) for entry in _entries("religious_community_name", context.lang, context.country)}
    entries = [entry for entry, name in at_home.items() if name is not None]
    labels = {entry: _labels_of_kind("religious_community_name", _type_labels("religious_membership", context), entry.value, entry.stratum) for entry in entries}
    if _structured(context):
        entries = [entry for entry in entries if labels[entry]]
    if not entries:
        raise Unfit("religious_membership: no community of the list is of the region of the home and has a field label of its kind")
    entry = rng.choice(entries)
    format = _format("religious_membership", context, context.lang, "community")
    if _structured(context):
        return _under(way, context, "religious_membership", at_home[entry], labels[entry], format,
                      _labels_of_kind("religious_community_name", common.english_labels("religious_membership"), entry.value, entry.stratum))
    return _in_phrase(way, context, "religious_member", at_home[entry], format)


# The words of a disease of an organ that persons of one sex have, in the six languages: a phrase that names a father carries no such disease
# of women, a phrase that names a mother none of men. A cancer of the breast is rare in men: no family history states it of a father.
_RELATIVE_SEXES = {
    "F": _words(r"ovar|ovár|eierstock|uter|utér|gebärmutter|cervix|zervix|cervical cancer|endometr|breast|mamm|\bmama\b|\bseno\b|\bsein\b|brustkrebs|"
                r"mammakarzinom|vagin|vulv"),
    "M": _words(r"prostat|próstat|testic|testíc|hoden|pénis|penis"),
}


@functools.cache
def _relatives_with(value: str) -> str:
    """The sex of the relatives who can have a condition: F or M for a disease of an organ of one sex (_RELATIVE_SEXES) and when every group
    of illnesses of the condition is of one sex (common.CONDITIONS), else any."""
    named = [sex for sex, words in _RELATIVE_SEXES.items() if words.search(value)]
    if len(named) == 1:
        return named[0]
    sexes = {common.CONDITIONS[index].sex for index in common._groups(common.CONDITION_FIELDS["diagnosis_or_condition"], value)}
    return sexes.pop() if len(sexes) == 1 else ANY


@maker("family_history_condition", serves=_serves_member("family_history_condition", "diagnosis_or_condition"))
def family_history_condition(rng: random.Random, context: Context) -> Made:
    """The disease of a relative of the person: a disease of the list of diagnosis_or_condition (FAMILY_HISTORY_STRATA). In running text it
    stands after a relation noun or a family-history cue (FAMILY_HISTORY), which stays outside the span; a phrase that names a mother carries
    no disease of men, and the other way round (_relatives_with). On a field or cell layout it stands under a field label of the entity type."""
    way = common.Way(rng, context, "family_history_condition")
    entries = [entry for entry in _entries("diagnosis_or_condition", context.lang, context.country) if entry.stratum in FAMILY_HISTORY_STRATA]
    format = _format("family_history_condition", context, context.lang, "relative")
    if _structured(context):
        return _under(way, context, "family_history_condition", rng.choice(entries).value, _type_labels("family_history_condition", context), format)
    entry = rng.choice(entries)
    relatives = {entry.sex, _relatives_with(entry.value)} - {ANY}
    phrases = [template for template, sex in FAMILY_HISTORY[context.lang] if not relatives - {sex} or sex == ANY and len(relatives) < 2]
    usable = [template for template in phrases if template.replace("{v}", entry.value).count(entry.value) == 1]
    if not usable:
        raise Unfit(f"family_history_condition: no phrase of {context.lang} can carry the condition {entry.value!r}")
    made = inside(rng.choice(usable).replace("{v}", entry.value), entry.value, format)
    return way.styled(dataclasses.replace(made, cue=cue_of(made.text, made.start, made.end)))


# A title or the word for the profession before the surname shows the practice of one person ("Notariat Dr. Keller", "Architetto Bellandi"):
# by the taxonomy that surname is a PERSON_NAME span and no ORGANIZATION span covers it, so such a pattern is no ORGANIZATION value.
TITLED_SLOT = re.compile(
    r"(?:\b(?:Me|Maître|Dr|Dra|Dott|Avv|Ing|Rag|Lic|Prof|Mag)\.?|\b(?:Dr|Dott)\.ssa"
    r"|\b(?:Notaio|Notaire|Notario|Notar|Notarin|Notário|Notária|Architetto|Avvocato|Dentista|Geometra|Rechtsanwalt|Rechtsanwältin))\s+\{surname\}")


@functools.cache
def _firm_patterns(lang: str, country: str) -> tuple[Entry, ...]:
    """The firm-name patterns of the list without the practice of one person (TITLED_SLOT)."""
    return tuple(entry for entry in _entries("professional_firm_name", lang, country) if not TITLED_SLOT.search(entry.value))


@maker("professional_firm_name", serves=_serves_names("professional_firm_name"))
def professional_firm_name(rng: random.Random, context: Context) -> Made:
    """A firm name of a pattern of the list, with pool surnames in its slots (never the surname of the person). On a field or cell layout its
    label fits the profession of the firm (_name_labels); a pattern without such a label is not taken there."""
    way, patterns = common.Way(rng, context, "professional_firm_name"), _firm_patterns(context.lang, context.country)
    patterns = tuple(entry for entry in patterns if _in_domain("professional_firm_name", entry.stratum, context.domain))
    if way.first is not None:
        patterns = tuple(entry for entry in patterns if format_of("professional_firm_name", context, entry) == way.first.format)
    labels = {entry: _name_labels("professional_firm_name", context.lang, context.country, entry.value, entry.stratum) for entry in patterns}
    english = {entry: _english_name_labels("professional_firm_name", entry.value, entry.stratum) for entry in patterns}
    if _structured(context):
        patterns = tuple(entry for entry in patterns if labels[entry])
        if way.first is not None:  # a further row of a column: a firm that the label of the first row can carry
            patterns = tuple(entry for entry in patterns if way.first.cue in common.sheet_labels(labels[entry], context, english[entry]))
    if not patterns:
        raise Unfit(f"professional_firm_name: no pattern of the list fits the domain {context.domain!r} of the document and the first row of its column")
    entry = rng.choice(patterns)
    name = SLOT.sub(lambda slot: _another(rng, context.pools["surname"], context.person.family), entry.value)
    format = format_of("professional_firm_name", context, entry)
    if _structured(context):
        return _under(way, context, "professional_firm_name", name, labels[entry], format, english[entry])
    return _plain(way, context, "professional_firm_name", name, format)


def _split_name(template: str, slot: str, name: str, name_type: str) -> tuple[str, tuple[Part, ...]]:
    """A Wi-Fi name with a name of the person in it, and its pieces: PERSON_NAME on the name, HOSTNAME on what stands before and after it."""
    start = template.index(slot)
    text = template.replace(slot, name)
    spans = ((0, start, "wifi_ssid"), (start, start + len(name), name_type), (start + len(name), len(text), "wifi_ssid"))
    parts = []
    for low, high, type_id in spans:
        piece = text[low:high]
        low, high = low + len(piece) - len(piece.lstrip()), high - len(piece) + len(piece.rstrip())
        if low < high:
            parts.append(Part(low, high, taxonomy.ENTITY[type_id].label_class, type_id))
    return text, tuple(parts)


def _router_format(context: Context, pattern: str) -> str:
    return _format("wifi_ssid", context, "DE", ROUTER_DEFAULT) if pattern.startswith("FRITZ!Box") else ROUTER_DEFAULT


@maker("wifi_ssid", serves=_serves_names("wifi_ssid"))
def wifi_ssid(rng: random.Random, context: Context) -> Made:
    """The network name of the household of the person, the same at every call (common.owned): a router default of the list, or a name with the
    family name or the given name of the person (a split span). A surname of two words gives no network name with a family name. In a column the
    person has a network of the format of the first row."""
    way, person, parts = common.Way(rng, context, "wifi_ssid"), context.person, ()
    roll = common.owned(person, "wifi_ssid").random()
    if way.first is not None:
        format = way.first.format
    elif roll < WIFI_FAMILY_SHARE and " " not in person.family:
        format = WIFI_WITH_FAMILY
    else:
        format = WIFI_HOTSPOT_FORMAT if WIFI_FAMILY_SHARE <= roll < WIFI_FAMILY_SHARE + WIFI_HOTSPOT_SHARE else ""
    owner = common.owned(person, f"wifi_ssid in the format {format}")
    if format == WIFI_WITH_FAMILY:
        if " " in person.family:
            raise Unfit(f"wifi_ssid: the surname {person.family!r} of two words gives no network name with a family name")
        name, parts = _split_name(way.pick(WIFI_FAMILY[context.lang], rng=owner), "{f}", person.family, "person_family_name")
    elif format == WIFI_HOTSPOT_FORMAT:
        name, parts = _split_name(WIFI_HOTSPOT[context.lang].replace("{d}", owner.choice(HOTSPOT_DEVICES)), "{g}", person.given, "person_given_name")
    else:
        patterns = [entry.value for entry in _entries("wifi_ssid", context.lang, context.country)]
        if way.first is not None:
            patterns = [pattern for pattern in patterns if _router_format(context, pattern) == way.first.format]
        if not patterns:
            raise Unfit("wifi_ssid: no network name of the list has the format of the first row of its column")
        pattern = owner.choice(patterns)
        name, format = SLOT.sub(lambda slot: owner.choice(SSID_ALPHABETS[slot.group()]), pattern), _router_format(context, pattern)
    if not _structured(context):
        return way.styled(Made(name, 0, len(name), format, _cue_word(rng, "wifi_ssid", context), parts))
    cue = way.first.cue if way.first is not None else common.field_label(rng, "wifi_ssid", context)
    return way.styled(Made(name, 0, len(name), format, cue, parts))


# ---- health codes and family ----

@maker("diagnosis_code", serves=_serves_names("diagnosis_code"), after=common.HEALTH_READS["diagnosis_code"])
def diagnosis_code(rng: random.Random, context: Context) -> Made:
    """An ICD-10 code of the list that the person can have (SEXED_CODES, CODE_AGES, the age of its group of illnesses) and that fits the other
    health values of the person on the sheet (common.of_the_patient). Unfit when the list holds none."""
    way, age, fits = common.Way(rng, context, "diagnosis_code"), common.age_in_years(context), common.of_the_patient("diagnosis_code", context)
    other_sex = SEXED_CODES["M" if context.person.sex == "F" else "F"]
    codes = [entry.value for entry in _entries("diagnosis_code", context.lang, context.country)
             if fits(entry.value) and not other_sex.search(entry.value)
             and all(low <= age <= high for codes_of_age, low, high in CODE_AGES if codes_of_age.search(entry.value))]
    if not codes:
        raise Unfit(f"diagnosis_code: no code of the list fits a person of {age} years and the other health values of the sheet")
    code = rng.choice(codes)
    if context.country == "DE" and way.takes("German sick note with certainty letter", CERTAINTY_LETTER_SHARE):
        code, format = f"{code} {rng.choice(CERTAINTY_LETTERS)}", "German sick note with certainty letter"
    else:
        format = _format("diagnosis_code", context, "BR", "ICD-10")
    if _structured(context):
        return _under(way, context, "diagnosis_code", code, _type_labels("diagnosis_code", context), format)
    return _in_phrase(way, context, "icd10", code, format)


@maker("treatment_code", serves=lambda country, lang: in_language(country, lang) and bool(taxonomy.formats_for("treatment_code", country, lang)))
def treatment_code(rng: random.Random, context: Context) -> Made:
    """A German PZN with a valid check digit; the number is random, not the number of a real product. The taxonomy has no verified format of
    another country."""
    way, check = common.Way(rng, context, "treatment_code"), 10
    while check == 10:  # a check digit of 10 is not issued
        body = f"{rng.randrange(1, 1_900_000):07d}"
        check = sum(position * int(digit) for position, digit in enumerate(body, 1)) % 11
    code, format = f"{body}{check}", "DE PZN, 8 digits"
    if _structured(context):
        return _under(way, context, "treatment_code", code, PZN_LABELS, format, PZN_LABELS)
    return way.styled(inside(f"PZN {code}", code, format, "PZN"))


@maker("family_composition", serves=_serves_listed("family_composition"))
def family_composition(rng: random.Random, context: Context) -> Made:
    """A family status of the list, or the number of dependent children of the person under its field label or in its phrase (two or more). A
    column whose first row stands under a label of the number holds numbers."""
    way = common.Way(rng, context, "family_composition")
    count = common.owned(context.person, "dependent_children").randint(0, 6)
    count_labels = common.sheet_labels(DEPENDANTS_LABELS[context.lang], context, DEPENDANTS_LABELS[common.ENGLISH])
    counted = way.first.cue in count_labels if way.first is not None else rng.random() < DEPENDANTS_SHARE
    if not counted or not _structured(context) and count < 2:
        return _listed("family_composition", rng, context)
    if common.age_in_years(context) < ADULT_LIFE:
        raise Unfit(f"family_composition: a person under {ADULT_LIFE} years has no dependent children")
    if _structured(context):
        return _under(way, context, "family_composition", str(count), DEPENDANTS_LABELS[context.lang], "fr" if context.lang == "fr" else "form line",
                      DEPENDANTS_LABELS[common.ENGLISH])
    return _in_phrase(way, context, "dependants", str(count), "fr" if context.lang == "fr" else "number of children")
