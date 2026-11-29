"""The entity type of a span of the annotator pass, where code can tell it without a model (decision D37, step 8).

The annotator finds a span with the name of its family (DATE, AMOUNT, LOCATION, HEALTH and the classes that are their own
family). code_kind() gives the entity type of the span where a shape, a cue or a list decides; None leaves the span to the
kind step of the model (wide_kind_model). The same function types the spans of old documents (wide_remap).

Rules, in this order:
a. DATE: a time stamp of date_shapes.CODE_DATE or of OTHER_STAMP (a day and a clock time in one string) is
   "datetime_timestamp". Every other date is "date_event" when the span holds a full day (day, month and year) and
   "date_partial" when it does not. Code types every date: the model never does. Hidden characters (zero width, soft hyphen)
   are taken out before the test.
b. A family with one entity type has that type (AMOUNT: "monetary_amount").
c. LOCATION with a birth-place cue ("born in", "Geburtsort", "lugar de nacimiento") is "place_of_birth". The cue stands before
   the span in its line (no comma, end of a sentence or new field between them), in the line above when the span is alone in its
   line, or in the header of its column (table, csv, fixed_width). Between the cue and the place stand at most BIRTH_CUE_WORDS
   words, or any number of BETWEEN_WORDS: articles, prepositions, the kind of area that the place is or lies in, "and raised",
   and the date of the birth ("nació en un municipio de la provincia de [Salta]", "born on 3 May 1987 in a small village near
   [Haifa]", and since batch 5 "born and raised in regional [New South Wales]"). Since the final step the French and the Italian
   form of "born and raised" are a cue as one phrase ("née et élevée à [Roubaix]", "nata e cresciuta in provincia di [Rovigo]"), and
   so are the first person and the plural of the Spanish and the Portuguese verb ("nací en", "nasci e cresci na cidade de [Salto]").
   "Naci" and "Nasci" with a capital and without the accent are also a name: they are a cue only right before a word that follows
   the verb ("Nasci em", "NASCI NUMA", not "Herr Naci Yilmaz aus [Duisburg]", "Il sig. Nasci di [Milano]").
   Known look-alikes, each a mask too many: the birth of an animal ("Le veau est né et élevé en [France]") reads as the birth of a
   person, as "né en" does; so does the start of a company ("Un'azienda nata e cresciuta in [Brianza]"); and "né et élevé loin de
   [Paris]" reads as a birth in the place, as "born far from" does.
   A form of "and raised" with a word that is
   also another verb counts only as a whole phrase right after the cue (AND_RAISED: "nasceu e foi criado em [Blumenau]"; "nació
   en 1980 y fue a [Madrid]" and "nació en 1975 y fue criada en [Rosario]" are not near: after the date of the birth the place
   is the place of the childhood). In German the verb may stand right after the place ("in [Graz] geboren"). With a cue farther back
   in the sentence the place may or may not be the birth place: code gives None and the model reads it. A cue of the sentence
   before is no cue.
d. LOCATION that the gazetteer knows is "country", "region_or_state" or "supranational_area". A name that is also a town
   (Berlin, Genève) is None.
e. HEALTH that is a code by its shape is "diagnosis_code" (ICD-10) or "treatment_code" (ATC, OPS, LOINC). The shapes that
   also fit a vertebra, a vitamin or a range (T12, B12, 1-632) count only after the name of their coding system in the line.
f. HEALTH that holds a term of MENTAL_HEALTH_TERMS has a type of the class MENTAL_HEALTH (mental_health_kind):
   "self_harm_or_suicidality" for a self-harm or suicide term, "psychotherapy_or_psychiatric_care" for psychotherapy and for
   psychiatric care without a condition word, else "mental_health_condition". A span with a digit (a score with its value
   is a test result) or with a substance word (an addiction is SUBSTANCE_USE) is left to the model: decision D44 puts these
   kinds before the mental-health list.

MENTAL_HEALTH_TERMS is the fixed list of decision D44, rule 2, in the six languages: the conditions of ICD-10 chapter F
without F10 to F19, self-harm and suicidality, psychotherapy and psychiatric care; inside: dementia, ADHD, autism, dyslexia
and the other learning disorders, intellectual disability, burnout; outside: insomnia and other sleep problems, Alzheimer's
and Parkinson's disease (the word "dementia" decides), and everyday mood words (stressed, sad, nervous, tired).
How a term matches (term_pattern): as whole words, without case and accents; "*" at the start or the end of a word stands for
any letters (German compounds, endings); a word without "*" may end in "s" or "es"; a hyphen of the term may be a space or
nothing in the text; a term in capitals (ADHD, TOC) matches only in capitals.
A listed word inside a phrase of OTHER_MEANING is no term: it names a body function, a device, a parasite or a region of the
abdomen there ("respiratory depression", "ST depression", "bipolar hemiarthroplasty", "schizonts", "dolor en hipocondrio
derecho"). OTHER_MEANING is no part of the list, so a change of it does not change the kind prompt of the model.
"""

from __future__ import annotations

import csv
import re
import unicodedata

from ..types import Span
from . import gazetteer
from .date_shapes import CODE_DATE, DAY_OF_MONTH, DD, ENGLISH_MONTH, FULL_DAY, HH, MM, MONTH, SIXTY, TIME, YEAR, numeric_day

ONE_TYPE = {"AMOUNT": "monetary_amount"}  # family with one entity type -> that type
HEADER_LAYOUTS = frozenset({"table", "csv", "fixed_width"})  # layouts where the header of a column is the cue of its cells

# ---- a. dates ----
MONTH_WORD = rf"(?i:{MONTH}|septiembre|octubre|jänner|feber)"  # date_shapes.MONTH lacks these Spanish and Austrian names
# A day, a month and a year in one string: in digits (also with the year first or without separators), or with the month in words.
HOLDS_FULL_DAY = re.compile(
    rf"(?<!\d)(?:{numeric_day(rf'(?:{YEAR}|[0-9]{{2}})')}|{YEAR}[-./]{MM}[-./]{DD}|{YEAR}{MM}{DD})(?!\d)"
    rf"|(?<!\d){DAY_OF_MONTH}(?:\.|er|º|°|st|nd|rd|th)?[ /-]?(?:de |del |of )?{MONTH_WORD},?[ /-]?(?:de |del |of )?{YEAR}(?!\d)"
    rf"|(?<![^\W\d_]){MONTH_WORD} {DAY_OF_MONTH}(?:st|nd|rd|th)?,? {YEAR}(?!\d)"
)
# Time stamps that date_shapes.CODE_DATE does not hold: the stamp of an EDIFACT header, YYMMDD:HHMM (date_shapes.EDIFACT_DATE); the C
# form with the year after the clock time (Sep 17 00:00:00 2001 +0100); the stamp of a photo file (2022:04:07 18:11:25); a day with a
# month name that date_shapes.MONTH lacks and its clock time (27 de septiembre de 2024, 20:36).
OTHER_STAMP = re.compile(
    rf"\d{{2}}{MM}{DD}:{HH}{SIXTY}"
    rf"|{ENGLISH_MONTH} {{1,2}}\d{{1,2}} {HH}:{SIXTY}:{SIXTY} {YEAR}(?: [+-]\d{{4}})?"
    rf"|{YEAR}:{MM}:{DD} {HH}:{SIXTY}:{SIXTY}(?:[+-]\d{{2}}:\d{{2}})?"
    rf"|{DAY_OF_MONTH} de (?i:septiembre|octubre) de {YEAR},? {TIME}"
)

# ---- c. birth-place cues ----
BIRTH_CUE_WORDS = 3
# "natural de" is a birth cue ("natural de Oaxaca"), but not after the noun of a product or of a park ("gas natural de Bolivia").
_NOT_NATIVE = "".join(rf"(?<!{word} )" for word in (
    "gas", "gás", "parque", "parc", "reserva", "agua", "água", "recurso", "recursos", "región", "região", "espacio", "espaço", "medio", "meio",
    "entorno", "paraje", "monumento", "patrimonio", "património", "patrimônio", "producto", "produto", "consecuencia", "consequência"))
_BIRTH_FIELD = (
    r"birth ?(?:place|city|town|country|state|province|county)|(?:place|city|town|country|state|province|county) (?:of )?birth|native of"
    r"|(?:lieu|ville|commune|pays|d[ée]partement|canton|province) (?:de )?naissance|natif de|native de"
    r"|geburts(?:ort|land|stadt|kanton|bundesland)|gebürtig"
    rf"|(?:lugar|ciudad|municipio|pa[ií]s|departamento|provincia|estado) (?:de )?nacimiento|{_NOT_NATIVE}natural d[eoa]"
    r"|(?:luogo|comune|citt[àa]|paese|stato|provincia) (?:di )?nascita|nativ[oa] di"
    r"|(?:local|cidade|concelho|munic[ií]pio|pa[ií]s|distrito|estado|freguesia) (?:de )?nascimento|naturalidade"
)
# "born", "geboren", "nacido/a", "nasceu" stand before the place with a few words between, and so do the first person and the
# plural of the Spanish and the Portuguese verb ("nací", "nacimos", "nacieron", "nasci", "nascemos", "nasceram"). The short forms
# "né(e)" and "nato/a" are also other words (the cream "nata", the alliance), so they count only with the preposition of a place
# or of a day after them, or with their form of "and raised" ("née et élevée", "né et a grandi", "nata e cresciuta", "nato e
# vissuto"; pilot 5b: 2 birth places after such a form had no PLACE_OF_BIRTH). "born to" and "born of" name the parents, not the
# place. "Naci" and "Nasci" are also a given name and a surname, in every language. A name has a capital and no accent: in that form
# the word is a cue only right before a word of AFTER_FIRST_PERSON ("Nasci em", "NASCI NUMA", "Naci el 3 de mayo"), so a name before
# a surname, a bracket, a line break or a word of another language is no cue ("Herr Naci Yilmaz aus [Duisburg]", "Dott. Nasci (sede
# di [Bologna])", "Il sig. Nasci di [Milano]"). "nací" with its accent and the word in small letters are no name ("NACÍ EN").
AFTER_FIRST_PERSON = "en|el|y|em|no|na|nos|nas|num|numa|a|e|dia"  # a place, a day, "and raised": Nací en, Nasci a 3 de maio, Nasci e cresci
_BIRTH_VERB = (
    r"born(?! (?:to|into|of)(?![^\W_]))|geboren|geb\.|nacid[oa](?:/a)?|naci[óo]|nacimos|nacieron"
    r"|nascid[oa](?:/a)?|nasceu|nascemos|nasceram"
    rf"|nací|(?-i:naci|nasci)|(?-i:N)(?:aci|asci)(?= (?:{AFTER_FIRST_PERSON})(?![^\W_]))"
    r"|né(?:e|\(e\))?s? (?:à|a|en|au|aux|dans|le)(?= )"
    r"|né(?:e|\(e\))?s? et (?:élevé(?:e|\(e\))?s?|(?:a |ai |j'ai |ont |avons )?grandi)(?= )"
    r"|nat[oaie](?:/a)? (?:a|ad|in|nel|nella|negli|nei|il)(?= )"
    r"|nat[oaie](?:/a)? ed? (?:cresciut|vissut)[oaie](?= )"
)
BIRTH_PLACE_CUE = re.compile(rf"(?<![^\W_])(?:{_BIRTH_FIELD}|{_BIRTH_VERB})(?![^\W\d_])", re.IGNORECASE)
KEY_PARTS = re.compile(r"(?<=[a-zà-ÿ])(?=[A-Z])|_")  # the word breaks of a field name: birthPlace, place_of_birth
# Between a cue and its place: the place belongs to other words (a new clause or field, or a word of the home or of the death).
NEW_CLAUSE = re.compile(
    r"[,;()\[\]{}!?\t]|\.(?:\s|$)|\S[:=](?:\s|$)"
    r"|(?<![^\W_])(?:liv(?:es?|ed|ing)|r[eé]sid|habit|domicil|wohn|lebt|viv|vit(?![^\W_])|mora(?![^\W_])|mora[dvn]|abita"
    r"|died|d[eé]c[eé]d|falleci|faleci|verstorben|gestorben)",
    re.IGNORECASE,
)
# The end of a sentence inside a line, as in wide_kind_model: a cue of the sentence before is no cue of the place.
SENTENCE_END = re.compile(r"(?:(?<=[^\W\d_])|(?<=\d{3})|(?<=[)\]\"”»]))[.!?…]\s+(?=[A-ZÀ-ÖØ-Þ])")
CUE_END = re.compile(r"^(?:[\s:=\"'>*|\-–\[(]|\.{2,}|_{2,})*")  # what stands between a field name and its value, with the marks of a form
VALUE_START = re.compile(r"[\s\"'>*|\[(]*$")  # the marks of a form right before a value: | [ Wengen ] |
VERB_AFTER = re.compile(r"\s(?:geboren|gebürtig)(?![^\W_])")  # German: "in [Graz] geboren", "aus [Graz] gebürtig"
DAY_DOT = re.compile(rf"(?<!\d)(\d{{1,2}})\.(?= ?{MONTH_WORD})")  # the dot of a day before its month ends no sentence: 25. März
# Words between a birth cue and its place that keep the place a place of birth, without accents. Other words may say that the place
# is of another fact ("born in Leeds and lives in [York]"), so with one of them the limit of BIRTH_CUE_WORDS holds.
BETWEEN_WORDS = frozenset((
    # articles and prepositions of a place or of a day
    "a an the in at on of near "
    "au aux en dans de du des d la le les l un une pres proche "
    "del los las el una cerca "
    "im der dem den des ein eine einem einer einen bei nahe von vom am an "
    "ad nel nella nello nei negli nelle di dei dello della dell il lo uno presso vicino "
    "em no na nos nas num numa do da dos das o um uma perto dia "
    # the kind of area, its size and its side
    "village town city hamlet suburb suburbs area region province state county district countryside outskirts part small little rural "
    "regional remote coastal outback north south east west northern southern eastern western "
    "commune ville hameau bourg quartier banlieue canton departement campagne environs peripherie petit petite rurale populaire nord sud est ouest "
    "municipio pueblo ciudad aldea localidad barrio colonia provincia estado departamento comunidad interior zona campo pequeno pequena popular "
    "norte sur este oeste "
    "dorf stadt kleinstadt gemeinde ort ortschaft provinz bundesland kreis landkreis bezirk kleinen kleiner kleine norden suden osten westen "
    "paese paesino comune citta cittadina villaggio frazione borgo regione quartiere entroterra piccolo piccola ovest "
    "aldeia vila cidade povoacao localidade freguesia concelho bairro regiao distrito area sul leste "
    # and raised
    "and raised grew up et grandi y e crecio creci se crio und aufgewachsen ed cresciuto cresciuta cresceu cresci"
).split())
# "and raised" in the forms whose words are also other verbs ("fue" is "went" and "was", "foi" and "fui" too, "criou" is "founded", "brought
# to", "me" is every reflexive verb): only the whole phrase, right after the cue, stands between a cue and its place like the BETWEEN_WORDS
# ("nació y fue criada en", "nascido e criado em", "born and brought up in", and in the first person "nací y fui criada en", "nací y me crié
# en", "nasci e me criei em"). After a date or a place of the birth the phrase names the place of the childhood ("born in 1970 and brought up in").
AND_RAISED = re.compile(r"^(?:and brought up|[ye] (?:fu[ei] |foi )?criad[oa]s?|e (?:se criou|me criei)|y me cri[eé])(?![^\W_])", re.IGNORECASE)
DATE_WORD = re.compile(rf"\d{{1,2}}(?:er|º|°|st|nd|rd|th)?|\d{{4}}|\d{{1,2}}[./-]\d{{1,2}}[./-]\d{{2,4}}|\d{{4}}-\d{{2}}-\d{{2}}|{MONTH_WORD}")
DELIMITERS = (",", ";", "\t", "|")
NEXT_CELL = re.compile(r" {2,}(?=\S)")  # in a header of columns of fixed width, the next cell starts after two spaces or more

# ---- e. code shapes ----
ICD10 = re.compile(r"[A-Z]\d{2}\.[0-9A-Z]{1,4}[*+!†]?(?: ?[GVAZ])?(?: ?[RLB])?")  # E11.9; M54.5 G; S72.001A
ICD10_SHORT = re.compile(r"[A-Z]\d{2}[*+!†]?(?: ?[GVAZ])?(?: ?[RLB])?")  # B20, I64: also a vertebra, a vitamin, a seat
ATC = re.compile(r"[ABCDGHJLMNPRSV]\d{2}[A-Z]{2}\d{2}")  # N02BE01
ATC_SHORT = re.compile(r"[ABCDGHJLMNPRSV]\d{2}[A-Z]{1,2}")  # N02BE: a level above the substance
OPS = re.compile(r"[1-9]-\d{2,3}\.[0-9a-z]{1,2}")  # 5-820.00
OPS_SHORT = re.compile(r"[1-9]-\d{2,3}")  # 1-632: also a range
LOINC = re.compile(r"\d{1,5}-\d")  # 2345-7: also a range or a score
ICD_CUE = re.compile(r"\b(?:ICD|CIM|CIE|CID|Dx|Diagnoseschlüssel)\b[^\n]*$", re.IGNORECASE)
ATC_CUE, OPS_CUE, LOINC_CUE = (re.compile(rf"\b{name}\b[^\n]*$") for name in ("ATC", "OPS", "LOINC"))

# ---- f. the mental-health list ----
MENTAL_HEALTH_TERMS: dict[str, tuple[str, ...]] = {
    "en": (
        "depressi*", "dysthymi*", "anxiety", "panic attack", "panic disorder", "phobia", "agoraphobi*", "claustrophobi*", "bipolar", "manic",
        "mania", "hypomani*", "cyclothymi*", "schizo*", "psychosis", "psychoses", "psychotic", "delusion*", "hallucinat*", "paranoi*",
        "catatoni*", "post-traumatic stress", "PTSD", "obsessive-compulsive", "OCD", "eating disorder", "anorexia nervosa", "bulimi*",
        "binge eating", "personality disorder", "self-harm*", "self-injur*", "suicid*", "psychotherap*", "psychiatr*", "dementia", "ADHD",
        "attention deficit", "autis*", "Asperger", "dyslexi*", "dyscalculi*", "dysgraphi*", "dyspraxi*", "learning disorder",
        "learning disabilit*", "learning difficult*", "intellectual disabilit*", "mental retardation", "burn-out", "mental illness",
        "mental disorder", "mental health", "adjustment disorder", "dissociative", "conversion disorder", "somatoform", "Tourette",
        "tic disorder", "selective mutism", "conduct disorder", "oppositional defiant", "attachment disorder", "kleptomani*",
        "trichotillomani*", "neurosis", "neuroses", "hypochondri*",
    ),
    "fr": (
        "dépressi*", "dysthymi*", "anxiété", "trouble anxieux", "anxio-dépressi*", "crise d'angoisse", "attaque de panique", "trouble panique",
        "phobie", "agoraphobi*", "claustrophobi*", "bipolaire", "bipolarité", "épisode maniaque", "maniaco-dépressi*", "hypomani*",
        "cyclothymi*", "schizo*", "psychose", "psychotique", "délirant*", "hallucinat*", "paranoï*", "catatoni*", "stress post-traumatique",
        "ESPT", "TSPT", "obsessionnel* compulsi*", "TOC", "trouble du comportement alimentaire", "trouble des conduites alimentaires",
        "trouble alimentaire", "anorexie mentale", "boulimi*", "trouble de la personnalité", "automutilation", "scarification", "suicid*",
        "psychothérap*", "psychiatr*", "démence", "TDAH", "déficit de l'attention", "trouble déficitaire de l'attention", "autis*", "Asperger",
        "dyslexi*", "dyscalculi*", "dysgraphi*", "dysorthographi*", "dyspraxi*", "trouble des apprentissages", "trouble de l'apprentissage",
        "trouble d'apprentissage", "déficience intellectuelle", "handicap mental", "retard mental", "burn-out", "épuisement professionnel",
        "maladie mentale", "trouble mental", "troubles mentaux", "trouble psychique", "santé mentale", "trouble de l'adaptation", "dissociatif",
        "dissociative", "trouble de conversion", "Tourette", "mutisme sélectif", "trouble des conduites", "trouble oppositionnel",
        "trouble de l'attachement", "kleptomani*", "névrose", "hypocondri*",
    ),
    "es": (
        "depresi*", "distimia", "ansiedad", "ataque de pánico", "crisis de pánico", "trastorno de pánico", "crisis de angustia", "fobia",
        "agorafobi*", "claustrofobi*", "bipolar", "bipolaridad", "episodio maníaco", "maníaco-depresiv*", "hipomaní*", "ciclotimia", "esquizo*",
        "psicosis", "psicótic*", "delirante", "alucinaci*", "paranoi*", "catatoni*", "estrés postraumático", "estrés post-traumático", "TEPT",
        "obsesivo-compulsiv*", "TOC", "trastorno de la conducta alimentaria", "trastorno alimentario", "trastorno alimenticio",
        "anorexia nerviosa", "bulimi*", "trastorno por atracón", "trastorno de la personalidad", "trastorno de personalidad", "trastorno límite",
        "autolesi*", "suicid*", "psicoterap*", "psiquiatr*", "psiquiátric*", "demencia", "TDAH", "déficit de atención", "autis*", "Asperger",
        "dislexi*", "disléxic*", "discalculia", "disgrafía", "dispraxia", "trastorno del aprendizaje", "trastorno de aprendizaje",
        "discapacidad intelectual", "retraso mental", "burn-out", "desgaste profesional", "agotamiento profesional", "enfermedad mental",
        "trastorno mental", "salud mental", "trastorno adaptativo", "trastorno de adaptación", "disociativ*", "trastorno de conversión",
        "Tourette", "mutismo selectivo", "trastorno de conducta", "trastorno negativista desafiante", "trastorno del apego", "cleptoman*",
        "neurosis", "hipocondr*",
    ),
    "de": (
        "depressi*", "*depression*", "*dysthymi*", "*angststörung*", "angsterkrankung*", "Neurose", "Neurosen", "Angstneurose", "Zwangsneurose", "Panikattacke*",
        "Panikstörung*", "Phobie", "Agoraphobie", "Klaustrophobie", "Sozialphobie", "soziale* Phobie", "bipolar*", "manisch-depressiv*",
        "manische* Episode", "Hypomanie", "Zyklothymie", "schizo*", "*psychose*", "psychotisch*", "Wahnvorstellung*", "wahnhaft*",
        "Halluzination*", "paranoi*", "katatoni*", "posttraumatisch*", "PTBS", "Zwangsstörung*", "Zwangserkrankung*", "Zwangsgedanken",
        "Zwangshandlung*", "*essstörung*", "Magersucht", "Anorexia nervosa", "bulimi*", "Binge-Eating*", "*persönlichkeitsstörung*",
        "selbstverletz*", "suizid*", "Selbstmord*", "psychotherap*", "psychiatr*", "Verhaltenstherapie", "*demenz*", "ADHS",
        "Aufmerksamkeitsdefizit*", "autis*", "Asperger*", "legastheni*", "Lese-Rechtschreib*", "Dyskalkulie", "Rechenschwäche", "Rechenstörung",
        "Dyslexie", "Lernbehinderung*", "Lernstörung*", "geistige* Behinderung", "Intelligenzminderung", "burn-out*", "Erschöpfungssyndrom",
        "psychische* Erkrankung*", "psychische* Störung*", "psychisch krank*", "Anpassungsstörung*", "dissoziativ*", "Konversionsstörung",
        "Tourette*", "Mutismus", "Störung des Sozialverhaltens", "Bindungsstörung*", "hypochond*", "somatoform*", "*belastungsstörung*",
    ),
    "it": (
        "depressi*", "distimia", "d'ansia", "ansia generalizzata", "ansia sociale", "attacco di panico", "attacchi di panico", "disturbo di panico",
        "fobia", "fobie", "agorafobi*", "claustrofobi*", "bipolar*", "episodio maniacale", "maniaco-depressiv*", "ipomani*", "ciclotimia",
        "schizo*", "psicosi", "psicotic*", "delirante", "allucinazion*", "paranoi*", "catatoni*", "stress post-traumatico", "DPTS",
        "ossessivo-compulsiv*", "DOC", "disturbo del comportamento alimentare", "disturbi del comportamento alimentare", "disturbo alimentare",
        "disturbi alimentari", "anoressia nervosa", "bulimi*", "disturbo di personalità", "disturbo della personalità", "disturbo borderline",
        "autolesionis*", "suicid*", "psicoterap*", "psichiatr*", "demenza", "demenze", "ADHD", "deficit di attenzione", "deficit dell'attenzione",
        "autis*", "Asperger", "dislessi*", "discalculia", "disgrafia", "disortografia", "disprassia", "disturbo dell'apprendimento",
        "disturbi dell'apprendimento", "disturbo specifico dell'apprendimento", "disturbi specifici dell'apprendimento", "DSA",
        "disabilità intellettiva", "ritardo mentale", "burn-out", "esaurimento professionale", "malattia mentale", "disturbo mentale",
        "disturbi mentali", "disturbo psichico", "salute mentale", "disturbo dell'adattamento", "dissociativ*", "disturbo di conversione",
        "Tourette", "mutismo selettivo", "disturbo della condotta", "disturbo oppositivo", "disturbo dell'attaccamento", "cleptomani*", "nevrosi",
        "ipocondri*",
    ),
    "pt": (
        "depressão", "depressões", "depressiv*", "distimia", "ansiedade", "ataque de pânico", "crise de pânico", "transtorno de pânico",
        "transtorno do pânico", "perturbação de pânico", "fobia", "agorafobi*", "claustrofobi*", "bipolar", "bipolaridade", "episódio maníaco",
        "maníaco-depressiv*", "hipomani*", "ciclotimia", "esquizo*", "psicose", "psicótic*", "delirante", "alucinaç*", "paranoi*", "catatoni*",
        "stress pós-traumático", "estresse pós-traumático", "TEPT", "PSPT", "obsessivo-compulsiv*", "TOC", "transtorno alimentar",
        "perturbação alimentar", "distúrbio alimentar", "anorexia nervosa", "bulimi*", "compulsão alimentar", "transtorno de personalidade",
        "transtorno da personalidade", "perturbação da personalidade", "perturbação de personalidade", "transtorno borderline",
        "perturbação borderline", "automutilação", "autolesão", "suicid*", "psicoterap*", "psiquiatr*", "psiquiátric*", "demência", "TDAH", "PHDA",
        "défice de atenção", "déficit de atenção", "autis*", "Asperger", "dislexi*", "disléxic*", "discalculia", "disgrafia", "dispraxia",
        "transtorno de aprendizagem", "perturbação da aprendizagem", "dificuldades de aprendizagem", "deficiência intelectual", "atraso mental",
        "burn-out", "esgotamento profissional", "doença mental", "transtorno mental", "transtornos mentais", "perturbação mental", "saúde mental",
        "transtorno de adaptação", "perturbação de adaptação", "dissociativ*", "transtorno de conversão", "Tourette", "mutismo seletivo",
        "transtorno de conduta", "transtorno opositor", "transtorno de apego", "cleptomani*", "neurose", "hipocondr*",
    ),
}
# Decision D44 puts the use, the addiction and the treatment of tobacco, alcohol and drugs before the mental-health list.
SUBSTANCE_WORD = re.compile(  # stems, for a text without accents
    r"alco|alko|drug|drog|substan|sustancia|sostanz|suchtm|cannabis|marihuana|marijuana|opio|opia|heroin|eroina|heroina"
    r"|cocain|kokain|nicotin|nikotin|tabac|tabak|tabag|tobacco|amphet|anfet|metanf|methamph|benzodiaz|toxico|tossico|toxiko",
    re.IGNORECASE,
)
# Phrases that hold a listed word with another clinical meaning, for a text without accents: the depression of a body function or
# of the ST segment, a device with two poles, a stage or a cell of the blood, the hypochondrium (a region of the abdomen), the
# angiography "DSA" of a text that is not Italian.
OTHER_MEANING = re.compile(
    r"(?:respirat|ventilat|atem|knochenmarks?|immun[o-]?|myelo|medull|midoll|cardio|kardio|kreislauf)[^\W\d_]*[ -]?depress[^\W\d_]*"
    r"|depres[^\W\d_]* (?:respirat|ventilat|medul|midoll|immun|miocard|myocard|de la moelle)[^\W\d_]*"
    r"|depres[^\W\d_]* (?:del|du|do) (?:segmento? )?st\b"
    r"|\bst[ -](?:segment[ -]|strecken[ -]?)?(?:depress[^\W\d_]*|senkung[^\W\d_]*)"
    r"|bipola[^\W\d_]*[ -]?(?:hemi|endo)?(?:arthroplast|prothes|prosthes|protes|elektro|electro|kauter|cauter|koagul|coagul|forceps|pinzette|diatherm)[^\W\d_]*"
    r"|(?:arthroplast|prothes|prosthes|protes|elektro|electro|kauter|cauter|koagul|coagul|forceps|pinzette|pince|pinza|diatherm)[^\W\d_]* bipola[^\W\d_]*"
    r"|(?:schizo|esquizo)(?:nt|gon|c[iy]t|zyt)[^\W\d_]*"
    r"|h?[iy]poch?ondri(?:os?|um)(?![^\W_])|hypocondres?(?![^\W_])|(?:right|left) hypochondriac|hypochondriac (?:region|area|pain)"
    r"|\bDSA\b(?= (?:der|des|of|de|du|[^\W\d_]*(?:angio|arteri|gefa|vess|vaisseau|aneurys|cerebr|zerebr|kontroll)))",
    re.IGNORECASE,
)
# The type of a term inside the class MENTAL_HEALTH, for a text without accents: self-harm and suicide; psychotherapy and psychiatric
# care. A psychiatric condition, illness or history is the condition, not the care.
SELF_HARM = re.compile(r"suicid|suizid|selbstmord|selbstverletz|self[ -]?(?:harm|injur)|autolesi|automutil|scarification", re.IGNORECASE)
PSYCHOTHERAPY = re.compile(r"ps[iy]c[oh]{1,2}t[eh]{1,2}rap|verhaltenstherap", re.IGNORECASE)
PSYCHIATRIC = re.compile(r"ps[iy](?:ch|qu)iatr", re.IGNORECASE)
CONDITION_WORD = re.compile(
    r"disorder|illness|disease|condition|diagnos|histor|trouble|maladie|patholog|antecedent|trastorno|enfermedad|patolog|storung|erkrankung|krankheit"
    r"|vorgeschichte|anamnes|disturb|malattia|transtorno|perturbac|doenca|comorbid|komorbid|sympt|sintom|episod|decompens|dekompens|descompens",
    re.IGNORECASE,
)
LETTERS = r"[^\W\d_]*"


def without_accents(text: str) -> str:
    return "".join(character for character in unicodedata.normalize("NFKD", text) if not unicodedata.combining(character))


def term_pattern(term: str) -> str:
    """The regex of one term of MENTAL_HEALTH_TERMS (see the module text), on a text without accents."""
    words = []
    for word in without_accents(term).split(" "):
        before = LETTERS if word.startswith("*") else ""
        after = LETTERS if word.endswith("*") else "(?:e?s)?"
        words.append(before + re.escape(word.strip("*")).replace(r"\-", "[ -]?") + after)
    return "[ -]".join(words)


def _terms(capitals: bool) -> re.Pattern:
    terms = sorted({term for terms in MENTAL_HEALTH_TERMS.values() for term in terms if term.isupper() == capitals})
    return re.compile(rf"(?<![^\W_])(?:{'|'.join(map(term_pattern, terms))})(?![^\W_])", 0 if capitals else re.IGNORECASE)


WORD_TERMS, CAPITAL_TERMS = _terms(capitals=False), _terms(capitals=True)


def plain(string: str) -> str:
    """The string without hidden characters (zero width, soft hyphen) and with plain apostrophes, hyphens and spaces."""
    return gazetteer.HIDDEN.sub("", string).translate(gazetteer.SIGNS)


def is_mental_health_term(text: str) -> bool:
    """True if the text holds a term of MENTAL_HEALTH_TERMS outside the phrases of OTHER_MEANING."""
    folded = OTHER_MEANING.sub(" ", without_accents(plain(text)))
    return bool(WORD_TERMS.search(folded) or CAPITAL_TERMS.search(folded))


def mental_health_kind(value: str) -> str | None:
    """The entity type of the class MENTAL_HEALTH for a health text that the fixed list decides (rule f), else None: a text
    without a term, with a digit (a score with its value) or with a substance word."""
    folded = without_accents(plain(value))
    if not is_mental_health_term(value) or re.search(r"\d", folded) or SUBSTANCE_WORD.search(folded):
        return None
    if SELF_HARM.search(folded):
        return "self_harm_or_suicidality"
    if PSYCHOTHERAPY.search(folded) or PSYCHIATRIC.search(folded) and not CONDITION_WORD.search(folded):
        return "psychotherapy_or_psychiatric_care"
    return "mental_health_condition"


def date_kind(value: str) -> str:
    """The entity type of a date by its shape (rule a)."""
    if CODE_DATE.fullmatch(value) and not FULL_DAY.fullmatch(value) or OTHER_STAMP.fullmatch(value):
        return "datetime_timestamp"
    return "date_event" if HOLDS_FULL_DAY.search(value) else "date_partial"


def _column(line: str, offset: int, delimiter: str) -> int:
    """The index of the cell of a delimited line that holds the character at `offset`."""
    return len(next(csv.reader([line[:offset]], delimiter=delimiter))) - 1


def _header_cue(text: str, line_start: int, start: int, end: int) -> bool:
    """True if the header of the column of text[start:end] holds a birth-place cue. The header is the first line of the block of
    lines (the lines after the last empty line) that holds the span. The column is counted by the delimiter of the header (comma,
    semicolon, tab, bar); in a header without one, by the place of the cue in the line (columns of fixed width)."""
    block_start = text.rfind("\n\n", 0, line_start) + 1
    header = text[block_start:line_start].lstrip("\n").split("\n")[0]
    delimiter = max(DELIMITERS, key=header.count)
    if delimiter in header:
        cells = next(csv.reader([header], delimiter=delimiter))
        column = _column(text[line_start:end], start - line_start, delimiter)
        return column < len(cells) and BIRTH_PLACE_CUE.search(KEY_PARTS.sub(" ", cells[column])) is not None
    cue = BIRTH_PLACE_CUE.search(header.replace("_", " "))
    if not cue:
        return False
    cell_end = NEXT_CELL.search(header, cue.end())
    return cue.start() - 1 <= start - line_start < (cell_end.end() if cell_end else len(header) + 1)


def _names_the_place(between: str) -> bool:
    """True if what stands between a birth cue and a place keeps the place the place of that birth (rule c)."""
    between = DAY_DOT.sub(r"\1", VALUE_START.sub("", CUE_END.sub("", between)))
    if NEW_CLAUSE.search(between):
        return False
    words = re.findall(r"[^\s']+", plain(between))
    listed = re.findall(r"[^\s']+", plain(AND_RAISED.sub(" ", between)))  # the words that must be BETWEEN_WORDS or a date
    return len(words) <= BIRTH_CUE_WORDS or all(without_accents(word).lower() in BETWEEN_WORDS or DATE_WORD.fullmatch(word) for word in listed)


def birth_place_cue(text: str, span: Span, layout: str) -> str | None:
    """ "near" when a birth-place cue names the span as a place of birth (rule c), "far" when a cue stands farther back in the
    sentence of the span, None without a cue."""
    line_start = text.rfind("\n", 0, span.start) + 1
    before = KEY_PARTS.sub(" ", text[line_start:span.start])
    after_cue = [before[cue.end():] for cue in BIRTH_PLACE_CUE.finditer(before)][-1:]  # what follows the last cue, if there is one
    if after_cue and _names_the_place(after_cue[0]) or VERB_AFTER.match(text, span.end):
        return "near"
    if after_cue and not SENTENCE_END.search(after_cue[0]):
        return "far"
    line_end = text.find("\n", span.end) if "\n" in text[span.end:] else len(text)
    alone = not text[line_start:span.start].strip(" \t\"'<>|-*") and not text[span.end:line_end].strip(" \t\"',;.<>|-*")
    if alone and line_start:
        above = KEY_PARTS.sub(" ", text[text.rfind("\n", 0, line_start - 1) + 1:line_start - 1])
        cue = BIRTH_PLACE_CUE.search(above)
        if cue and not CUE_END.sub("", above[cue.end():]).strip(" \t.)]?"):
            return "near"
    if layout in HEADER_LAYOUTS and _header_cue(text, line_start, span.start, span.end):
        return "near"
    return None


def code_shape(text: str, span: Span) -> str | None:
    """ "diagnosis_code" or "treatment_code" when the whole span is a code of a clinical coding system by its shape (rule e)."""
    value = plain(text[span.start:span.end])
    line = text[text.rfind("\n", 0, span.start) + 1:span.start]
    if ICD10.fullmatch(value) or ICD10_SHORT.fullmatch(value) and ICD_CUE.search(line):
        return "diagnosis_code"
    if (ATC.fullmatch(value) or OPS.fullmatch(value) or ATC_SHORT.fullmatch(value) and ATC_CUE.search(line)
            or OPS_SHORT.fullmatch(value) and OPS_CUE.search(line) or LOINC.fullmatch(value) and LOINC_CUE.search(line)):
        return "treatment_code"
    return None


def code_kind(text: str, span: Span, layout: str) -> str | None:
    """The entity type of a span of the annotator pass where code can tell it, else None (the rules a to f of the module text).

    `span.label` is the name of a family (which is the name of its v1 class): DATE, AMOUNT, LOCATION, HEALTH. A span of another
    family has no rule. `layout` is the layout of the document type (taxonomy.LAYOUTS).
    """
    value = plain(text[span.start:span.end])
    if span.label == "DATE":
        return date_kind(value)
    if span.label in ONE_TYPE:
        return ONE_TYPE[span.label]
    if span.label == "LOCATION":
        cue = birth_place_cue(text, span, layout)
        if cue:
            return "place_of_birth" if cue == "near" else None
        return gazetteer.kind(value)
    if span.label == "HEALTH":
        code = code_shape(text, span)
        if code:
            return code
        return mental_health_kind(value)
    return None
