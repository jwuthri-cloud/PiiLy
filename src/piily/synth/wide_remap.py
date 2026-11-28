"""v2 labels for the documents of label space v1 (decision D38): the 56 classes become the 70 without a new text.

    python -m piily.synth.wide_remap apply --docs <v1 docs.jsonl> --out <dir> [--kinds <kinds.jsonl>]
    python -m piily.synth.wide_remap find --docs <v2 docs.jsonl of step 2> --sheets <v1 sheets.jsonl> --out <dir> --workers N
    python -m piily.synth.wide_remap sweep --docs <v2 docs.jsonl of step 2 or 3> --out <dir> --workers N

apply: code only, no model call. Without --kinds it is step 1 of the old-document plan; with the rows of
`python -m piily.synth.wide_kind_model` it is step 2. The text, the offsets, the ids and the order of the documents and of
their spans never change: only the label of a span, its entity type and the meta of the document do.

Rules for each span, in this order:
1. A span with an entity type (a value of the sheet) takes its class from V1_TYPE_CLASS, the 76 entity types that moved to
   another class. Every other typed span keeps its class. An entity type that the taxonomy does not know is an error.
2. Type region_or_state: REGION_OR_COUNTRY when the gazetteer knows the name, when the text is 2 or 3 capital letters, when
   it is a region code of the pool of its country ("St" for Steiermark), or when the name is a region of the state of the
   document that is also a town or a plain word (Bern, Buenos Aires, Norte: the type says that it is the region). Else
   LOCATION with the type district_or_county: the v1 pool of this type also holds départements, counties and provinces
   below the first level.
3. Type datetime_timestamp without a clock time: DATE with the type date_event.
4. Type mental_health_condition whose text is a substance entry of the v1 pool stratum "addiction" (alcohol dependence):
   SUBSTANCE_USE with the type addiction_or_dependence; whose text is a sleep problem or Alzheimer's or Parkinson's disease
   without a term of the list (insomnia): HEALTH_CONDITION with the type diagnosis_or_condition. Type diagnosis_or_condition
   or disability_or_impairment that the list of wide_kinds decides (TDAH; not a text with a digit or a substance word):
   MENTAL_HEALTH with the type of wide_kinds.mental_health_kind.
   A place of the sheet (city, district, region, country) right after a birth-place cue (wide_kinds.birth_place_cue:
   "Pays de naissance : [France]"): PLACE_OF_BIRTH with the type place_of_birth, as code_kind labels the same place without
   a type. This rule needs the text around the span, so it is no rule of v1_sheets().
5. A span without an entity type (a span of the annotator pass): wide_kinds.code_kind gives its type where a shape, a cue
   or the gazetteer decides, and KIND_CLASS gives the class of that type.
6. Step 1: a span that code cannot type keeps its v1 class, or the residual class of a split family (RESIDUAL: HEALTH ->
   HEALTH_CONDITION), with the type "". meta["relabel"]["residual"] counts these spans.
7. Step 2: the type of such a span comes from the kinds row of its document (index in the sorted spans -> entity type).
   A document without a row, or with a row that does not type each of these spans (the code rules changed after the kind
   run), keeps its step 1 labels and is counted. apply stops when more than MAX_WITHOUT_ROW of the documents are in this
   case, when the text hash of a row differs, or when the rows hold more than one prompt hash.

The output is <out>/docs.jsonl with the meta of a v2 document (label_space, span_types, span_sources: "sheet" for a span
that had a type in v1 and "annotator" for the others, annotated_classes, relabel) and <out>/manifest.json with the counts.
A document that is not of label space v1 is an error.

v1_sheets() reads a v1 sheets.jsonl as v2 sheets: the class and the entity type of each piece by the rules 1 to 4, without
the birth-place rule.

find and sweep are the steps 3 and 4 of the old-document plan: they label what v1 left without a label. Both make model calls.
The text, the ids, the order and every span of a document stay, with the offsets, the entity type and the source of each span;
a span gets another class only in the three cases that are named below. Both commands take documents after step 2 (every span
has an entity type) that pass policy.check_doc. A document of step 1 alone stays as it is and is listed in failed.jsonl. A
document that the pass rejects (Rejected, NotPlaced), or whose new labels break the data format (two new spans that touch, a
span that ends on white space: "labels not written"), is not dropped either: it stays as it is, without the step in
meta["relabel"]["steps"], and failed.jsonl has its id and the reason. Both commands can stop and go on: each document gets one
row in <out>/found.jsonl (sweep: swept.jsonl) when it is done, also a rejected one, and a document with a row makes no call
again. To ask a rejected document again, remove its row. A last row without its line end (the run was killed inside it) is cut
from the file and its document is asked again. A row holds the hashes of the prompts, of the text and of the spans of its
document; rows of another prompt, another text or other spans are refused. docs.jsonl, failed.jsonl and the report are
written when every document has its row.

The decision calls of both steps (decide) go through write.call with their own short system text (DECISION_SYSTEM): the
system text of the find pass says that a numbered mark is a date or an amount, and these calls give other classes.

find (step 3): wide_annotate.annotate reads the document with every span as a given span and with the v1 sheet of the document
(v1_sheets: the look-alikes of the sheet are marked), so the pass only adds spans. Each new span has the class and the entity
type of the kind step and the source "annotator". A span of the pass that touches a span of the document is not added: the
row lists it and the report counts it ("additions_on_a_span"). The known case is a whole time stamp in the place of a date of
the document: the date stays ("stamps_not_replaced" counts these dates). Then two class changes (decision D38):
a span of the annotator pass that is ORGANIZATION and stands after a word of membership (MEMBERSHIP_CUE) can become RELIGION,
POLITICAL_OR_UNION, SEXUAL_ORIENTATION or SUBSTANCE_USE, and one that is AMOUNT and stands after a word of maintenance or
garnishment (MAINTENANCE_CUE) can become INCOME. Code numbers these spans, and the model decides each in one call per document
(decide). The new entity type is the one of CHANGED_TYPE; a union by a word of a trade union (UNION_WORD: Gewerkschaft, syndicat,
sindicato, sindacato, trade union; not the bare word "union", which also names parties) has UNION_TYPE. Output:
<out>/docs.jsonl (relabel.steps gets 3) and <out>/find_report.json (additions and class changes per class, entity type,
language and source set).

sweep (step 4): the values of closed classes that the old writer wrote itself. Candidates: the hits of closed_patterns.hits
(outside every span), and the spans of the sheet that are REFERENCE_NUMBER in a document of the domains health and pharmacy and
stand after a word of an accession, a specimen or a prescription (HEALTH_NUMBER_CUE). One call per document with a candidate:
the model gives each the class of its pattern (PATTERN_CLASSES; the prompt names it) or NONE. A hit with a class is a new span
with the source "annotator" and the entity type of its class (SWEEP_TYPE; fhir_patient_reference_id for a person_record_id hit that is a HEALTH_ID; the type of
its shape for a code that wide_kinds knows). A reference number can only become HEALTH_ID: the span keeps its offsets and its
source. Output: <out>/docs.jsonl (relabel.steps gets 4) and <out>/sweep_report.json (hits and decisions per pattern).
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import threading
from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path

import anthropic

from .. import policy
from ..types import Doc, Span, read_jsonl, write_jsonl
from . import closed_patterns, gazetteer, taxonomy, wide_annotate, wide_kind_model, wide_kinds
from .date_shapes import HH, HOUR, SIXTY
from .wide_types import WideSheet, read_sheets
from .write import LANGUAGES, USAGE_KEYS, Rejected, call

V1, V2 = "v1", "v2"
STRATA = Path(__file__).resolve().parents[3] / "data" / "synth" / "remap" / "v1_strata.json"
MAX_WITHOUT_ROW = 0.01  # share of the documents that may keep their step 1 labels in step 2

# v2 class -> the v1 entity types that moved to it (results/logs/v2_build/architect/v1_type_moves.json).
_MOVED = {
    "NATIONAL_ID": (
        "ar_dni", "at_bpk", "at_personalausweis_zmr", "be_eid_card_number", "be_national_register_number", "br_rg",
        "br_titulo_eleitor", "ch_identity_card_number", "civil_registry_record_number", "co_cedula",
        "de_personalausweis_number", "es_dni", "es_nie", "fr_cni_number", "fr_nne", "gb_electoral_roll_number",
        "identity_document_number_foreign", "it_carta_identita_number", "it_tessera_elettorale", "mx_curp", "mx_ine_voter_card",
        "pt_cartao_cidadao_number", "us_voter_registration_number",
    ),
    "TAX_ID": (
        "ar_cuil_cuit", "at_steuernummer", "au_tfn", "br_cpf", "co_nit_person", "de_etin", "de_steuer_id", "de_steuernummer",
        "fr_numero_fiscal", "gb_utr", "it_codice_fiscale", "mx_rfc_person", "pt_nif", "us_itin",
    ),
    "SOCIAL_SECURITY_NUMBER": (
        "at_svnr", "au_centrelink_crn", "br_ctps", "br_pis_nis", "ca_sin", "ch_ahv", "de_rvnr", "es_nuss", "fr_nir", "gb_nino",
        "ie_ppsn", "mx_nss", "pt_niss", "us_ssn",
    ),
    "BIOMETRIC_ID": ("biometric_template_reference",),
    "TRAVEL_BOOKING_REFERENCE": ("eticket_number", "flight_booking_reference", "travel_booking_reference"),
    "PLACE_OF_BIRTH": ("place_of_birth",),
    "REGION_OR_COUNTRY": ("country", "region_or_state"),
    "TIMESTAMP": ("datetime_timestamp",),
    "HEALTH_CONDITION": (
        "allergy_or_intolerance", "cause_of_death", "diagnosis_or_condition", "disability_or_impairment",
        "pregnancy_or_reproductive_status", "symptom_or_clinical_finding",
    ),
    "MEDICATION": ("medication_dose", "medication_name"),
    "MEDICAL_PROCEDURE": ("medical_device_or_implant", "procedure_or_surgery", "therapy_or_care_service", "vaccination_status"),
    "MEDICAL_TEST_RESULT": ("lab_result_or_vital",),
    "MEDICAL_CODE": ("diagnosis_code", "treatment_code"),
    "GENETIC_DATA": ("genetic_finding",),
    "MENTAL_HEALTH": ("mental_health_condition",),
}
V1_TYPE_CLASS = {entity_type: name for name, entity_types in _MOVED.items() for entity_type in entity_types}

# v2 class -> the entity types that wide_kinds.code_kind and the kind step of the model (wide_kind_model.KIND_TYPES) can give.
_KINDS = {
    "DATE": ("date_event", "date_partial"),
    "TIMESTAMP": ("datetime_timestamp",),
    "AMOUNT": ("monetary_amount",),
    "LOCATION": ("city", "district_or_county", "named_place_or_facility"),
    "REGION_OR_COUNTRY": ("country", "region_or_state", "supranational_area"),
    "PLACE_OF_BIRTH": ("place_of_birth",),
    "HEALTH_CONDITION": (
        "diagnosis_or_condition", "symptom_or_clinical_finding", "disability_or_impairment", "pregnancy_or_reproductive_status",
        "allergy_or_intolerance", "cause_of_death",
    ),
    "MEDICATION": ("medication_name", "medication_dose"),
    "MEDICAL_PROCEDURE": ("procedure_or_surgery", "therapy_or_care_service", "medical_device_or_implant", "vaccination_status"),
    "MEDICAL_TEST_RESULT": ("lab_result_or_vital",),
    "GENETIC_DATA": ("genetic_finding",),
    "MENTAL_HEALTH": ("mental_health_condition", "psychotherapy_or_psychiatric_care", "self_harm_or_suicidality"),
    "SUBSTANCE_USE": ("drug_use", "tobacco_use", "alcohol_use", "addiction_or_dependence", "substance_use_treatment"),
    "MEDICAL_CODE": ("diagnosis_code", "treatment_code"),
    "AGE": ("age_in_years", "age_of_infant", "age_band"),
    "GENDER": ("gender_or_sex", "gender_identity"),
    "NATIONALITY": ("nationality_or_citizenship", "immigration_status"),
    "MARITAL_STATUS": ("marital_status", "family_composition", "legal_capacity_status"),
    "OCCUPATION": ("occupation_or_job_title", "employment_status", "employment_record_fact", "security_clearance_or_military_status"),
    "EDUCATION": ("degree_or_qualification", "grade_or_mark", "school_class_or_year"),
    "INCOME": ("salary_or_income", "balance_or_debt", "credit_score", "benefit_received", "payment_default_status", "tax_or_asset_fact"),
    "PHYSICAL_DESCRIPTION": ("appearance_feature", "height_or_weight"),
    "ETHNICITY": ("ethnic_origin", "ethnicity_census_category", "language_spoken"),
    "RELIGION": ("religion_or_belief", "religion_admin_code"),
    "POLITICAL_OR_UNION": ("political_view_statement", "political_party_membership", "trade_union_membership"),
    "SEXUAL_ORIENTATION": ("sexual_orientation_term", "sex_life_statement"),
    "CRIMINAL_RECORD": ("offence_or_charge", "conviction_or_sentence"),
    "ORGANIZATION": (
        "company_name", "public_body_name", "medical_facility_name", "school_or_university_name", "bank_or_insurer_name",
        "association_or_club_name", "union_or_party_name", "religious_community_name", "care_or_custody_facility_name",
        "professional_firm_name",
    ),
}
KIND_CLASS = {entity_type: name for name, entity_types in _KINDS.items() for entity_type in entity_types}

# v1 class of a split family -> the class of its spans that have no entity type after step 1 (every other class stays).
RESIDUAL = {"HEALTH": "HEALTH_CONDITION"}
REGION_CODE = re.compile(r"[^\W\d_]{2,3}")  # with str.isupper: 2 or 3 capital letters (SP, VD, BY, NSW)
PLACE_TYPES = frozenset({"city", "district_or_county", "region_or_state", "country"})  # a place of the sheet that is no place of birth by its type
# Decision D44, rule 2, puts these outside MENTAL_HEALTH (a text without accents): sleep problems, Alzheimer's and Parkinson's disease.
OUTSIDE_MENTAL_HEALTH = re.compile(
    r"insomn|schlaf|sleep|sommeil|sueno|sonno|(?<![^\W_])sono(?![^\W_])|nightmare|cauchemar|pesadilla|pesadelo|incub|albtr|alptr|alzheimer|parkinson",
    re.IGNORECASE,
)
# What the v2 text of TIMESTAMP puts inside the span and a v1 span may leave right after it: AM or PM, the unit, the zone.
AFTER_STAMP = re.compile(r" ?(?:[ap]\.?m\.?(?![^\W_])|Uhr(?![^\W_])|h(?![^\W_])|UTC|GMT|[+-]\d{2}:?\d{2}(?!\d))", re.IGNORECASE)
CLOCK_TIME = re.compile(rf"{HOUR}:{SIXTY}|T{HH}{SIXTY}|\d{{12}}")  # 09:14; T091407; 202202271015
ESCAPE = re.compile(r"\\u([0-9a-fA-F]{4})")  # a character of a JSON string that a post transform wrote as an escape


class RowDoesNotFit(ValueError):
    """The kinds row of a document does not type each span that code leaves without a type."""


@dataclass(frozen=True)
class Relabelled:
    """One span of a v1 document with its v2 label."""

    span: Span
    entity_type: str  # "" for a residual span of step 1
    source: str  # "sheet" or "annotator"
    rule: str  # the name of the rule that gave the label, for the manifest


@cache
def _strata() -> tuple[frozenset[str], dict[str, frozenset[str]]]:
    """The substance entries of the v1 pool stratum "addiction" (folded), and country key -> the region codes of its v1 pool."""
    data = json.loads(STRATA.read_text(encoding="utf-8"))
    substance = frozenset(gazetteer.folded(value) for values in data["addiction"]["substance"].values() for value in values)
    return substance, {country: frozenset(codes) for country, codes in data["region_codes"].items()}


def unescaped(value: str) -> str:
    """The value as it reads: without the JSON escapes and the HTML entities of a post transform (Baden-W&#252;rttemberg)."""
    return html.unescape(ESCAPE.sub(lambda match: chr(int(match.group(1), 16)), value))


def typed_class(entity_type: str, v1_class: str, value: str, country: str) -> tuple[str, str, str]:
    """The v2 class, the v2 entity type and the name of the rule for a v1 span or sheet piece with an entity type (rules 1 to 4).

    `value` is the text of the span, `country` the country key of its document or sheet.
    """
    if entity_type not in taxonomy.ENTITY:
        raise ValueError(f"unknown entity type {entity_type!r}")
    value = unescaped(value)
    substance, region_codes = _strata()
    if entity_type == "region_or_state":
        code = REGION_CODE.fullmatch(value) and value.isupper() or value in region_codes.get(country, ())
        if gazetteer.kind(value) is not None or code:
            return "REGION_OR_COUNTRY", entity_type, "region"
        if gazetteer.region_of(value, country):
            return "REGION_OR_COUNTRY", entity_type, "region_also_a_town"
        return "LOCATION", "district_or_county", "region_below_first_level"
    if entity_type == "datetime_timestamp" and not CLOCK_TIME.search(wide_kinds.plain(value)):
        return "DATE", "date_event", "timestamp_without_clock"
    if entity_type == "mental_health_condition":
        if gazetteer.folded(value) in substance:
            return "SUBSTANCE_USE", "addiction_or_dependence", "addiction"
        if OUTSIDE_MENTAL_HEALTH.search(wide_kinds.without_accents(value)) and not wide_kinds.is_mental_health_term(value):
            return "HEALTH_CONDITION", "diagnosis_or_condition", "outside_mental_health"
    if entity_type in ("diagnosis_or_condition", "disability_or_impairment"):
        kind = wide_kinds.mental_health_kind(value)
        if kind:
            return "MENTAL_HEALTH", kind, "mental_health_term"
    if entity_type in V1_TYPE_CLASS:
        return V1_TYPE_CLASS[entity_type], entity_type, "type_table"
    return v1_class, entity_type, "kept"


def text_sha256(doc: Doc) -> str:
    return hashlib.sha256(doc.text.encode()).hexdigest()


def relabelled(doc: Doc, kinds_row: dict | None = None) -> list[Relabelled]:
    """The spans of a v1 document with their v2 labels, in the order of the document (the rules of the module text)."""
    name = f"{doc.source}/{doc.id}"
    if doc.meta.get("label_space") != V1:
        raise ValueError(f"{name}: the label space is {doc.meta.get('label_space')!r}: only a v1 document gets v2 labels")
    types = doc.meta["span_types"]
    if len(types) != len(doc.spans) or doc.spans != sorted(doc.spans):
        raise ValueError(f"{name}: the spans must be sorted and meta['span_types'] must have one entry for each")
    if kinds_row is not None and (kinds_row["id"] != doc.id or kinds_row["text_sha256"] != text_sha256(doc)):
        raise ValueError(f"{name}: the kinds row is of another document or of another text (id {kinds_row['id']!r})")
    found = []
    for index, (span, entity_type) in enumerate(zip(doc.spans, types, strict=True)):
        if entity_type:
            try:
                country = doc.meta["country"] if entity_type == "region_or_state" else ""  # only the region rule reads the country
                label, kind, rule = typed_class(entity_type, span.label, doc.text[span.start:span.end], country)
            except ValueError as problem:
                raise ValueError(f"{name}: {problem}") from None
            if kind in PLACE_TYPES and wide_kinds.birth_place_cue(doc.text, span, doc.meta["layout"]) == "near":
                label, kind, rule = "PLACE_OF_BIRTH", "place_of_birth", "birth_place_cue"
            found.append(Relabelled(replace(span, label=label), kind, "sheet", rule))
            continue
        kind, rule = wide_kinds.code_kind(doc.text, span, doc.meta["layout"]), "code_kind"
        if kind is None and kinds_row is not None:
            kind, rule = kinds_row["types"].get(str(index)), "kinds"
            if kind is None:
                raise RowDoesNotFit(f"{name}: the kinds row has no type for span {index} ({span.label})")
            if kind not in KIND_CLASS or taxonomy.family(KIND_CLASS[kind]) != span.label:
                raise ValueError(f"{name}: the kinds row gives span {index} ({span.label}) the type {kind!r}")
        if kind is None:
            found.append(Relabelled(replace(span, label=RESIDUAL.get(span.label, span.label)), "", "annotator", "residual"))
        else:
            found.append(Relabelled(replace(span, label=KIND_CLASS[kind]), kind, "annotator", rule))
    return found


def relabel(doc: Doc, kinds_row: dict | None = None) -> tuple[Doc, list[Relabelled]]:
    """The v2 document of a v1 document (types.Doc, decision D36) and its spans with the rule of each: step 1 without a kinds
    row, step 2 with the row of the document.

    Raise ValueError for a document that is not v1, for an unknown entity type and for a row of another text; raise RowDoesNotFit
    when the row does not type each span that code leaves without a type.
    """
    found = relabelled(doc, kinds_row)
    # The annotated classes of the families that were complete in v1. MEDICAL_CODE is a closed class of the HEALTH family.
    annotated = [name for family in doc.meta["annotated_classes"] for name in taxonomy.FAMILIES.get(family, (family,))
                 if taxonomy.CLASS[name].completion == "annotated"]
    meta = {
        **doc.meta,
        "label_space": V2,
        "span_types": [item.entity_type for item in found],
        "span_sources": [item.source for item in found],
        "annotated_classes": annotated,
        "relabel": {"from": V1, "steps": [1] if kinds_row is None else [1, 2], "residual": sum(item.rule == "residual" for item in found)},
    }
    return replace(doc, spans=[item.span for item in found], meta=meta), found


def relabel_doc(doc: Doc, kinds_row: dict | None = None) -> Doc:
    """The v2 document of a v1 document (see relabel)."""
    return relabel(doc, kinds_row)[0]


def kinds_rows(path: Path) -> dict[str, dict]:
    """Document id -> its row of a kinds.jsonl. Raise when the rows hold more than one prompt hash or an id twice."""
    rows: dict[str, dict] = {}
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            row = json.loads(line)
            if row["id"] in rows:
                raise ValueError(f"{path}: two rows for the document {row['id']!r}")
            rows[row["id"]] = row
    prompts = sorted({row["prompt_sha"] for row in rows.values()})
    if len(prompts) > 1:
        raise ValueError(f"{path}: the rows hold {len(prompts)} prompt hashes ({', '.join(sha[:12] for sha in prompts)}): one kind prompt for one set")
    return rows


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def apply(docs_path: Path, out: Path, kinds_path: Path | None = None) -> dict:
    """Write <out>/docs.jsonl (every input document, with v2 labels) and <out>/manifest.json; return the manifest."""
    if (out / "docs.jsonl").exists():
        raise ValueError(f"{out / 'docs.jsonl'} is there: a set is written once, use a new folder")
    rows = kinds_rows(kinds_path) if kinds_path else None
    moves: Counter = Counter()  # (v1 class, v2 class, rule) -> spans
    by_language: Counter = Counter()  # (v2 class, language) -> spans
    residual: Counter = Counter()  # v2 class -> spans without an entity type
    steps: Counter = Counter()
    stamps_cut_short = 0  # TIMESTAMP spans with AM or PM, the unit or the zone right after the span (the v1 cut; offsets never change)
    without_row, not_fitting, written = [], [], []
    for doc in read_jsonl(docs_path):
        row = rows.get(doc.id) if rows is not None else None
        if rows is not None and row is None:
            without_row.append(doc.id)
        try:
            new, found = relabel(doc, row)
        except RowDoesNotFit:
            not_fitting.append(doc.id)
            new, found = relabel(doc)
        written.append(new)
        steps[",".join(map(str, new.meta["relabel"]["steps"]))] += 1
        for old, item in zip(doc.spans, found, strict=True):
            moves[old.label, item.span.label, item.rule] += 1
            by_language[item.span.label, doc.lang] += 1
            residual[item.span.label] += item.rule == "residual"
            stamps_cut_short += item.span.label == "TIMESTAMP" and AFTER_STAMP.match(doc.text, item.span.end) is not None
    if len(without_row) + len(not_fitting) > MAX_WITHOUT_ROW * len(written):
        raise ValueError(f"{len(without_row)} of {len(written)} documents have no kinds row and {len(not_fitting)} have a row that does not fit: "
                         f"more than {MAX_WITHOUT_ROW:.0%}. Run the kind step again for them ({(without_row + not_fitting)[:5]} ...)")
    spans = sum(moves.values())
    manifest = {
        "label_space": V2,
        "input": {"path": str(docs_path), "sha256": sha256_of(docs_path), "documents": len(written), "spans": spans},
        "kinds": None if rows is None else {
            "path": str(kinds_path), "sha256": sha256_of(kinds_path), "rows": len(rows),
            "prompt_sha": next(iter(rows.values()))["prompt_sha"] if rows else None,
            "documents_without_row": without_row, "documents_with_a_row_that_does_not_fit": not_fitting,
        },
        "documents_per_steps": dict(sorted(steps.items())),
        "residual_spans": {"total": sum(residual.values()), "per_v2_class": {name: count for name, count in sorted(residual.items()) if count}},
        "timestamp_spans_with_unit_or_zone_after": stamps_cut_short,
        "spans_per_v1_class": _totals(moves, 0),
        "spans_per_v2_class": _totals(moves, 1),
        "spans_per_rule": _totals(moves, 2),
        "moves": [{"v1_class": old, "v2_class": new, "rule": rule, "spans": count} for (old, new, rule), count in sorted(moves.items())],
        "spans_per_v2_class_and_language": {
            name: {lang: count for (other, lang), count in sorted(by_language.items()) if other == name}
            for name in sorted({name for name, _ in by_language})
        },
    }
    write_jsonl(out / "docs.jsonl", written)
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return manifest


def _totals(moves: Counter, part: int) -> dict[str, int]:
    """The spans per value of one part of the keys of `moves` (0: v1 class, 1: v2 class, 2: rule)."""
    totals: Counter = Counter()
    for key, count in moves.items():
        totals[key[part]] += count
    return dict(sorted(totals.items()))


def v1_sheets(path: Path) -> Iterator[WideSheet]:
    """The sheets of a v1 sheets.jsonl with v2 classes: each piece of a value or a block gets the class and the entity type of
    the rules 1 to 4, from its entity type and its text. key_language stays "" (the sheet was built before round 5)."""
    for sheet in read_sheets(path):
        for holder in (*sheet.values, *sheet.blocks):
            for piece in holder.pieces:
                try:
                    piece.label_class, piece.entity_type, _ = typed_class(piece.entity_type, piece.label_class, holder.text[piece.start:piece.end], sheet.country)
                except ValueError as problem:
                    raise ValueError(f"{path}: sheet {sheet.id}: {problem}") from None
        yield sheet

# ---- steps 3 and 4: find and sweep (see the module text) ----

STEP_FIND, STEP_SWEEP = 3, 4
CUE_WINDOW = 40  # characters right before a span, in its line, in which a cue word counts
OPEN, CLOSE = "⟦", "⟧"  # the mark characters of the prompts of wide_annotate
_WORD = r"(?<![^\W_])(?:{})(?![^\W_])"
# A word of membership in a body, in the six languages: member of, Mitglied, membre de, miembro de, membro di, membro de, and the
# words of a parish and a congregation.
MEMBERSHIP_CUE = re.compile(_WORD.format(
    r"members?(?:hip)?|parish\w*|congrega\w+|mitglied\w*|pfarr\w*|\w*gemeinde|membres?|adh[ée]rent(?:e|s|es)?|paroiss\w+|congr[ée]gation|"
    r"miembros?|afiliad[oa]s?|parroquia\w*|feligres\w*|membr[oi]s?|iscritt[oaie]|tesserat[oaie]|parrocchia\w*|filiad[oa]s?|par[óo]quia\w*"), re.IGNORECASE)
# A word of a maintenance payment or of a garnishment, in the six languages.
MAINTENANCE_CUE = re.compile(_WORD.format(
    r"maintenance|alimony|(?:child|spousal)[ \t]+support|garnish\w*|\w*unterhalt\w*|\w*pfändung\w*|gepfändet\w*|pensions?[ \t]+alimentaires?|saisies?|"
    r"pensi[óo]n[ \t]+alimenticia|pensi[óo]n[ \t]+de[ \t]+alimentos|manutenci[óo]n|embarg\w+|alimenti|mantenimento|pignora\w+|"
    r"pens[ãa]o[ \t]+de[ \t]+alimentos|pens[ãa]o[ \t]+aliment[íi]cia|penhora\w*"), re.IGNORECASE)
# A word of a number of one patient that v1 gave the class REFERENCE_NUMBER: accession, specimen, prescription, Rx and their forms.
HEALTH_NUMBER_CUE = re.compile(_WORD.format(
    r"accession|specimen|sample|prescription|rx|rezept\w*|verordnung\w*|proben?\w*|ordonnance|pr[ée]l[èe]vement|[ée]chantillon|receta|prescripci[óo]n|"
    r"muestra|ricetta|prescrizione|campione|accettazione|receita|prescri[çc][ãa]o|amostra|requisi[çc][ãa]o"), re.IGNORECASE)
# A word of a trade union. Not the bare word "union": it also names parties (Christlich Demokratische Union, Union pour un mouvement
# populaire, Unión Cívica Radical). Not "sindaca" (a mayor).
UNION_WORD = re.compile(_WORD.format(
    r"\w*gewerkschaft\w*|syndicat\w*|syndical\w*|syndiqu\w+|sindicat\w*|sindical\w*|sindacat\w*|sindacal\w*|(?:trade|labou?r)[ \t-]+unions?"), re.IGNORECASE)
# The system text of the decision calls of both steps. The rules of a step stand in the user message, under its first line.
# The three texts (this one, CLASS_CHECK_RULES, SWEEP_RULES) ran against the model on made-up old documents of the six languages, two
# runs each (results/logs/v2_build/olddocs-2/probe). tests/test_wide_remap.py pins their hashes: a text that changes needs a new probe.
DECISION_SYSTEM = (
    "You check the labels of personal data in one document. The user message gives the rules, then the document.\n"
    f"In the document, {OPEN}CLASS|text{CLOSE} marks a span that has a label and stays as it is, and {OPEN}?number|text{CLOSE} marks a candidate that "
    "code numbered. The marks are not part of the document.\n"
    "Decide every candidate: read the text around it, then give its number and one class that the rules allow for it, or NONE as the rules say. "
    "Decide each candidate by itself and by what this document states. Never change the ends of a candidate and never add one."
)

# The two class changes of step 3: the class of a span of the annotator pass -> the cue before it and the classes that it can get.
CHANGE_CUE = {"ORGANIZATION": MEMBERSHIP_CUE, "AMOUNT": MAINTENANCE_CUE}
CHANGED_CLASSES = {"ORGANIZATION": ("RELIGION", "POLITICAL_OR_UNION", "SEXUAL_ORIENTATION", "SUBSTANCE_USE"), "AMOUNT": ("INCOME",)}
# The entity type of a span with a new class. A union has UNION_TYPE where a word of UNION_WORD stands in the span or before it in its line;
# a union that the text names by its acronym alone gets the party type (same class).
CHANGED_TYPE = {"RELIGION": "religious_membership", "POLITICAL_OR_UNION": "political_party_membership", "SEXUAL_ORIENTATION": "sexual_orientation_term",
                "SUBSTANCE_USE": "self_help_group_membership", "INCOME": "maintenance_or_garnishment"}
UNION_TYPE = "trade_union_membership"
CLASS_CHECK_HEAD = "CLASS CHECK OF AN OLD DOCUMENT"  # first line of the prompt of the class changes
CLASS_CHECK_RULES = (
    "This document has the labels of an earlier version of the classes. Code numbered the spans whose class may be another one today: "
    f"{OPEN}?number|value{CLOSE}. Every other mark is a span that stays. Decide every numbered span in \"candidates\": give its number and its new "
    "class, or NONE when the span keeps the class that it has today.\n"
    "- A span that is ORGANIZATION today is the name of a body after a word of membership. Where the text states that a certain person is a member "
    "of the body, or belongs to it (a person that the document names or describes: the client, the author, a relative), and this shows the religion, "
    "the political opinion or the trade-union membership, the sexual orientation or a substance use of that person, the span is RELIGION (a church, "
    "a parish, a religious community), POLITICAL_OR_UNION (a party, a trade union), SEXUAL_ORIENTATION (an association of lesbian, gay or bisexual "
    "people) or SUBSTANCE_USE (a self-help group for alcohol or drugs; not one for gambling, gaming or another habit without a substance). Every "
    "other body is NONE: a sports club, an employer, a school, a "
    "professional body or chamber, a body that acts in the text and is not named as the membership of a person. The members of a body as a group "
    "are no certain person: in \"the members of the union handed out leaflets\" and \"members of the parish lent the hall\" the body is NONE.\n"
    "- A span that is AMOUNT today is a sum after a word of maintenance or garnishment. A maintenance payment that a person pays or gets, and a "
    "sum that a garnishment takes from the wages or the account of a person, are INCOME. Every other sum is NONE: the cost of the maintenance of a "
    "machine or a building, a fee, a price."
)

# Step 4: the classes that the model can give to a candidate, and the entity type of a new span of each class.
SWEEP_CLASSES = ("PASSWORD", "API_KEY_TOKEN", "BANK_ACCOUNT", "HEALTH_ID", "CUSTOMER_ID", "DEVICE_ID", "MEDICAL_CODE", "TRAVEL_BOOKING_REFERENCE")
SWEEP_TYPE = {"PASSWORD": "basic_auth_encoded", "API_KEY_TOKEN": "oauth_client_secret", "BANK_ACCOUNT": "loan_or_credit_account_number",
              "HEALTH_ID": "order_accession_specimen_or_report_number", "CUSTOMER_ID": "account_or_user_id_uuid", "DEVICE_ID": "medical_device_serial_or_udi",
              "MEDICAL_CODE": "lab_or_billing_code", "TRAVEL_BOOKING_REFERENCE": "travel_booking_reference"}
PATTERN_TYPE = {("person_record_id", "HEALTH_ID"): "fhir_patient_reference_id"}  # (pattern, class) -> a type that says more than the one of the class
REFERENCE_PATTERN = "reference_number_after_health_cue"  # the name of the candidates that are spans of the sheet, beside closed_patterns.PATTERN_NAMES
REFERENCE_CLASS, HEALTH_NUMBER_CLASS = "REFERENCE_NUMBER", "HEALTH_ID"
# Pattern of a candidate -> the classes that it can get (the table of closed_patterns): code knows the class, the model says if the string is such a value.
PATTERN_CLASSES = {"basic_auth": ("PASSWORD",), "client_secret": ("API_KEY_TOKEN",), "loan_number": ("BANK_ACCOUNT",), "health_order_number": ("HEALTH_ID",),
                   "person_record_id": ("CUSTOMER_ID", "HEALTH_ID"), "udi": ("DEVICE_ID",), "medical_code": ("MEDICAL_CODE",),
                   "booking_reference": ("TRAVEL_BOOKING_REFERENCE",), REFERENCE_PATTERN: (HEALTH_NUMBER_CLASS,)}
HEALTH_DOMAINS = frozenset({"health", "pharmacy"})
SWEEP_HEAD = "CLOSED VALUES OF AN OLD DOCUMENT"  # first line of the prompt of step 4
SWEEP_RULES = (
    "This document has the labels of an earlier version of the classes. Code numbered the strings that can be a value of one of these classes "
    f"and have no label of it today: {OPEN}?number|value{CLOSE}. Every other mark is a span that stays. A line after these rules names, for each "
    "numbered string, the class that it can get. Decide every numbered string in \"candidates\": give its number and that class, or NONE when the "
    "string is no value of the class or when its ends are not exactly those of the value.\n"
    "- PASSWORD: the Base64 of a login and a password after \"Authorization: Basic\".\n"
    "- API_KEY_TOKEN: the secret of an application or a client (client_secret), a token. The client id and a name of the code in the place of the "
    "value are NONE.\n"
    "- BANK_ACCOUNT: the number of a loan, a mortgage or a credit agreement of a person. The number of a credit note (avoir, Gutschrift, nota de "
    "crédito) is NONE.\n"
    "- HEALTH_ID: a number that a care provider gives to one patient or to one of the patient's records: an accession, a specimen, an order, a "
    "report or a prescription number, and the id of a patient or of a patient record in every shape, also a UUID after a field or a path that names "
    "the patient (Patient/, patient_id, id_paciente). A lot number, an invoice number and an order of a shop are NONE.\n"
    "- CUSTOMER_ID: a UUID or a hash that is the id of the record or the account of one person, in a field or a path that names the person "
    "(user_id, /members/). Not the id of a patient: that is HEALTH_ID. A trace, request or session id is NONE.\n"
    "- DEVICE_ID: the unique device identifier (UDI) of a device of one patient, with its serial part.\n"
    "- MEDICAL_CODE: a code of a clinical coding system (ICD, ATC, LOINC) in the record of a person.\n"
    "- TRAVEL_BOOKING_REFERENCE: the booking reference of a flight, a train, a hotel or a rental. A flight number is NONE.\n"
    f"A numbered string that is {REFERENCE_CLASS} today is a span of the document: it can only become {HEALTH_NUMBER_CLASS}, or NONE when it stays "
    "what it is."
)


def decision_schema(classes: tuple[str, ...]) -> dict:
    """The answer format of a decision call: one entry per numbered candidate, with one of the classes or NONE."""
    entry = {"type": "object", "properties": {"number": {"type": "integer"}, "class": {"type": "string", "enum": [*classes, "NONE"]}},
             "required": ["number", "class"], "additionalProperties": False}
    return {"type": "object", "properties": {"candidates": {"type": "array", "items": entry}}, "required": ["candidates"], "additionalProperties": False}


def prompt_sha(*texts: str) -> str:
    return hashlib.sha256("\n".join(texts).encode()).hexdigest()


def check_types(pairs: list[tuple[str, str]]) -> None:
    """Raise if an entity type of (class, entity type) is not a type of that class in the taxonomy."""
    wrong = [f"{kind} ({name})" for name, kind in pairs if kind not in taxonomy.ENTITY or taxonomy.ENTITY[kind].label_class != name]
    if wrong:
        raise ValueError(f"the taxonomy has no such entity type of the class: {', '.join(wrong)}")


def old_documents(docs_path: Path, out: Path, step: int, steps_before: tuple[list[int], ...]) -> tuple[list[Doc], set[str]]:
    """The documents of a set for one step, and the ids of those that the step can read (they are at step 2).

    Raise for a document that is no old document of label space v2 (apply made none of it), for one that breaks the data format
    (policy.check_doc), for one whose steps are not one of `steps_before` or [1], for an id that stands twice, and when the output
    folder is the folder of the input.
    """
    if (out / "docs.jsonl").resolve() == docs_path.resolve():
        raise ValueError(f"{out}: the output folder holds the input: give a new folder")
    docs = list(read_jsonl(docs_path))
    ids = Counter(doc.id for doc in docs)
    twice = sorted(doc_id for doc_id, count in ids.items() if count > 1)
    if twice:
        raise ValueError(f"{docs_path}: two documents have the id {twice[0]}")
    ready = set()
    for doc in docs:
        name = f"{doc.source}/{doc.id}"
        if doc.meta.get("label_space") != V2 or "relabel" not in doc.meta:
            raise ValueError(f"{name}: step {step} reads only an old document of label space v2 (the output of apply)")
        if doc.spans != sorted(doc.spans):
            raise ValueError(f"{name}: the spans must be sorted")
        policy.check_doc(doc)
        steps = doc.meta["relabel"]["steps"]
        if steps in steps_before:
            ready.add(doc.id)
        elif steps != [1]:
            raise ValueError(f"{name}: step {step} needs a document with the steps {' or '.join(map(str, steps_before))}, not {steps}")
    return docs, ready


def not_at_step_2(doc: Doc) -> str:
    return f"not at step 2: the steps of the document are {doc.meta['relabel']['steps']}"


def spans_sha256(doc: Doc) -> str:
    """Hash of the spans of a v2 document with the entity type and the source of each."""
    entries = [[span.start, span.end, span.label, kind, source] for span, kind, source in zip(doc.spans, doc.meta["span_types"], doc.meta["span_sources"], strict=True)]
    return hashlib.sha256(json.dumps(entries).encode()).hexdigest()


def stored_rows(path: Path) -> dict[str, dict]:
    """Document id -> its row, for the rows of a row file (none when the file is not there). Each row is one line that ends with a
    line feed. A last line without one is the row of a run that was killed inside it: it is cut from the file, with one line on
    stderr, so that its document is asked again. Raise for every other line that is no row."""
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    whole = text[:text.rfind("\n") + 1]
    if whole != text:
        path.write_text(whole, encoding="utf-8")
        print(f"{path}: the last row has no line end (a run stopped inside it): cut {len(text) - len(whole)} characters; its document is asked again", file=sys.stderr)
    rows = {}
    for number, line in enumerate(whole.split("\n")[:-1], 1):  # not splitlines: a reason can hold U+2028 of a text
        try:
            row = json.loads(line)
        except json.JSONDecodeError as problem:
            raise ValueError(f"{path}: line {number} is no row ({problem}): remove the line to ask its document again") from None
        rows[row["id"]] = row
    return rows


def rows_of(path: Path, docs: list[Doc], prompts: dict[str, str], job: Callable[[Doc], dict], workers: int) -> dict[str, dict]:
    """Document id -> its row, for every document: the rows of the file, and for each other document the row of `job`, written to
    the file as soon as it is done. A row holds the id, the hash of the text, the hash of the spans and the hashes of the prompts.

    Raise when the file holds a row of another prompt, of another text or of other spans (the set was labelled again). An error of
    a job stops the run; the rows that are written stay, and the next run goes on from them.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    done = stored_rows(path)
    other = sorted(doc_id for doc_id, row in done.items() if any(row.get(key) != value for key, value in prompts.items()))
    if other:
        raise ValueError(f"{path} holds rows of another prompt ({', '.join(other[:5])}): use a new folder")
    for doc in docs:
        if doc.id in done and done[doc.id]["text_sha256"] != text_sha256(doc):
            raise ValueError(f"{path}: {doc.id}: the row is of another text")
        if doc.id in done and done[doc.id].get("spans_sha256") != spans_sha256(doc):
            raise ValueError(f"{path}: {doc.id}: the row is of other spans: use a new folder")
    writing = threading.Lock()
    with path.open("a", encoding="utf-8") as file:
        def run(doc: Doc) -> dict:
            row = {"id": doc.id, "text_sha256": text_sha256(doc), "spans_sha256": spans_sha256(doc), **prompts, **job(doc)}
            with writing:
                file.write(json.dumps(row, ensure_ascii=False) + "\n")
                file.flush()
            return row

        with ThreadPoolExecutor(workers) as pool:
            new = list(pool.map(run, [doc for doc in docs if doc.id not in done]))
    return {**done, **{row["id"]: row for row in new}}


def after_cue(text: str, span: Span, cue: re.Pattern[str]) -> bool:
    """True if a word of the cue stands in the CUE_WINDOW characters right before the span, in its line."""
    start = max(text.rfind("\n", 0, span.start) + 1, span.start - CUE_WINDOW)
    return cue.search(text, start, span.start) is not None


def numbered(places: list[tuple[int, int]]) -> list[Span]:
    """The places as candidates: spans with the labels "?1", "?2", ... in reading order."""
    return [Span(start, end, f"?{number}") for number, (start, end) in enumerate(sorted(places), 1)]


def marked(text: str, spans: list[Span]) -> str:
    """The text with a mark around each span, in the form of the prompts of wide_annotate: the label, then the characters."""
    parts, end = [], 0
    for span in sorted(spans):
        parts += [text[end:span.start], f"{OPEN}{span.label}|{text[span.start:span.end]}{CLOSE}"]
        end = span.end
    return "".join(parts) + text[end:]


def decide(client: anthropic.Anthropic, head: str, rules: str, doc: Doc, today: dict[Span, str], allowed: dict[Span, tuple[str, ...]],
           classes: tuple[str, ...]) -> tuple[dict[Span, str], Counter]:
    """One decision call for a document: the class that the model gives to each candidate that gets one, and the token usage.

    `allowed`: each candidate (a span with the label "?n") -> the classes that it can get. `today`: the candidates that are a
    span of the document -> the class of that span; the prompt names it, and the span has no mark of its own. For every other
    candidate the prompt names the classes that it can get. Every other span of the document is a plain mark. A candidate with
    the decision NONE is not in the result.
    Raise Rejected for a text with a mark character and for an answer that stops at the token limit (write.call), and NotPlaced
    after two answers that do not decide every candidate or give one a class that it cannot get.
    """
    if OPEN in doc.text or CLOSE in doc.text:
        raise Rejected("the text holds a mark character")
    places = {(span.start, span.end) for span in today}
    marks = [span for span in doc.spans if (span.start, span.end) not in places]
    names = "".join(f"\n{candidate.label} is {today[candidate]} today." if candidate in today else
                    f"\n{candidate.label} can be {' or '.join((*allowed[candidate], 'NONE'))}." for candidate in sorted(allowed))
    kind = taxonomy.DOCUMENT[doc.meta["document_type"]].name
    prompt = f"{head}\n{rules}{names}\n\nLanguage: {LANGUAGES[doc.lang]}\nKind of document: {kind}\n\nDOCUMENT\n{marked(doc.text, [*marks, *allowed])}"
    schema = decision_schema(classes)
    usage: Counter = Counter()
    problems: list[str] = []
    for _ in range(2):
        retry = f"\n\nAn earlier answer was not usable: {'; '.join(problems)}. Answer again in full." if problems else ""
        answer, used = call(client, wide_annotate.MODEL, DECISION_SYSTEM, prompt + retry, schema, max_tokens=4000 + len(doc.text))
        usage.update(used, calls=1)
        chosen, problems = wide_annotate.decided(answer["candidates"], sorted(allowed))
        by_place = {(span.start, span.end): span.label for span in chosen}
        given = {candidate: by_place[candidate.start, candidate.end] for candidate in allowed if (candidate.start, candidate.end) in by_place}
        problems += [f"candidate {candidate.label} can be {' or '.join((*allowed[candidate], 'NONE'))}, not {name}"
                     for candidate, name in sorted(given.items()) if name not in allowed[candidate]]
        if not problems:
            return given, usage
    raise wide_annotate.NotPlaced(f"decisions not placed: {'; '.join(problems)}", dict(usage))


def with_labels(doc: Doc, added: dict[Span, str], changed: dict[Span, tuple[str, str]], step: int) -> Doc:
    """The old document after one more step. `added`: new spans -> their entity types; they get the source "annotator". `changed`:
    spans of the document -> their new class and entity type; they keep their offsets and their source. Raise when a span of
    `changed` is no span of the document, when a new span touches a span of the document or another new span, and when the
    document then breaks the data format (policy.check_doc)."""
    if missing := sorted(set(changed) - set(doc.spans)):
        raise ValueError(f"{doc.source}/{doc.id}: {missing[0]} of step {step} is no span of the document")
    entries = [(replace(span, label=changed[span][0]) if span in changed else span, changed[span][1] if span in changed else kind, source)
               for span, kind, source in zip(doc.spans, doc.meta["span_types"], doc.meta["span_sources"], strict=True)]
    entries = sorted([*entries, *((span, kind, "annotator") for span, kind in added.items())])
    for (one, _, _), (other, _, _) in zip(entries, entries[1:], strict=False):
        if other.start < one.end:
            raise ValueError(f"{doc.source}/{doc.id}: the span {other} of step {step} touches the span {one}")
    relabel = {**doc.meta["relabel"], "steps": [*doc.meta["relabel"]["steps"], step]}
    meta = {**doc.meta, "span_types": [kind for _, kind, _ in entries], "span_sources": [source for _, _, source in entries], "relabel": relabel}
    labelled = replace(doc, spans=[span for span, _, _ in entries], meta=meta)
    policy.check_doc(labelled)
    return labelled


def not_written(doc: Doc, added: dict[Span, str], changed: dict[Span, tuple[str, str]], step: int) -> str | None:
    """Why the labels of a step cannot be written into the document (with_labels raises), as the reason of a failed row; else None."""
    try:
        with_labels(doc, added, changed, step)
    except ValueError as problem:
        return f"labels not written: {problem}"
    return None


def totals(items: list[tuple[Doc, str, str]]) -> dict:
    """The counts of spans of one kind (document, class or change, entity type): the total, and per class, entity type, language and source set."""
    def per(values: list[str]) -> dict[str, int]:
        return dict(sorted(Counter(values).items()))

    return {"total": len(items), "per_class": per([name for _, name, _ in items]), "per_entity_type": per([kind for _, _, kind in items]),
            "per_language": per([doc.lang for doc, _, _ in items]), "per_source_set": per([doc.source for doc, _, _ in items])}


def run_report(docs: list[Doc], rows: dict[str, dict]) -> dict:
    """The part of a report that both steps share: the documents, the failed ones with their reasons, the calls and the tokens."""
    failed = {doc.id: rows[doc.id]["failed"] for doc in docs if rows[doc.id]["failed"]}
    usage: Counter = Counter()
    for doc in docs:
        usage.update(rows[doc.id]["usage"])
    return {"documents": len(docs), "failed": failed, "failed_per_cause": dict(sorted(Counter(reason.partition(":")[0] for reason in failed.values()).items())),
            "calls": usage["calls"], "tokens": {key: usage[key] for key in USAGE_KEYS}}


def write_step(out: Path, name: str, docs: list[Doc], written: list[Doc], rows: dict[str, dict], report: dict) -> None:
    """Write docs.jsonl, failed.jsonl (id, reason and usage of each document that stays as it is) and the report of a step."""
    write_jsonl(out / "docs.jsonl", written)
    failed = [{"id": doc.id, "reason": rows[doc.id]["failed"], "usage": rows[doc.id]["usage"]} for doc in docs if rows[doc.id]["failed"]]
    (out / "failed.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in failed), encoding="utf-8")
    (out / name).write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def class_candidates(doc: Doc) -> list[tuple[Span, str]]:
    """The spans of an old document whose class step 3 can change, as numbered candidates, each with its class of today: a span of the
    annotator pass that is ORGANIZATION after a word of membership or AMOUNT after a word of maintenance or garnishment (CHANGE_CUE)."""
    found = [span for span, source in zip(doc.spans, doc.meta["span_sources"], strict=True)
             if source == "annotator" and span.label in CHANGE_CUE and after_cue(doc.text, span, CHANGE_CUE[span.label])]
    return list(zip(numbered([(span.start, span.end) for span in found]), [span.label for span in found], strict=True))


def changed_type(doc: Doc, span: Span, name: str) -> str:
    """The entity type of a span of the document that gets the class `name` in step 3 (CHANGED_TYPE; UNION_TYPE for a union)."""
    line_start = doc.text.rfind("\n", 0, span.start) + 1
    union = name == taxonomy.ENTITY[UNION_TYPE].label_class and UNION_WORD.search(doc.text, line_start, span.end)
    return UNION_TYPE if union else CHANGED_TYPE[name]


def found_labels(row: dict) -> tuple[dict[Span, str], dict[Span, tuple[str, str]]]:
    """The labels of a row of step 3 as with_labels takes them: the new spans, and the spans of the document with a new class."""
    return ({Span(entry["start"], entry["end"], entry["label"]): entry["type"] for entry in row["added"]},
            {Span(entry["start"], entry["end"], entry["from"]): (entry["label"], entry["type"]) for entry in row["changed"]})


def found_row(client: anthropic.Anthropic, doc: Doc, sheet: WideSheet) -> dict:
    """What step 3 finds in one old document, as the part of its row: the new spans, the spans of the pass that touch a span of the
    document (not added), the spans with a new class, how many dates of the document the pass would replace by a time stamp, the
    reason when the document stays as it is, and the token usage."""
    usage: Counter = Counter()
    row = {"added": [], "on_a_span": [], "changed": [], "candidates": 0, "stamps_not_replaced": 0, "failed": None}
    try:
        result = wide_annotate.annotate(client, sheet, doc.text, doc.spans)
        usage.update(result.usage)
        entries = [({"start": span.start, "end": span.end, "label": span.label, "type": kind}, any(span.start < old.end and old.start < span.end for old in doc.spans))
                   for span, kind in sorted(result.types.items())]
        candidates = class_candidates(doc)
        today, given = dict(candidates), {}
        row["candidates"] = len(candidates)
        if candidates:
            given, used = decide(client, CLASS_CHECK_HEAD, CLASS_CHECK_RULES, doc, today, {candidate: CHANGED_CLASSES[name] for candidate, name in candidates},
                                 tuple(name for names in CHANGED_CLASSES.values() for name in names))
            usage.update(used)
        row["added"] = [entry for entry, on_a_span in entries if not on_a_span]
        row["on_a_span"] = [entry for entry, on_a_span in entries if on_a_span]
        row["changed"] = [{"start": candidate.start, "end": candidate.end, "from": today[candidate], "label": name,
                           "type": changed_type(doc, candidate, name)} for candidate, name in sorted(given.items())]
        row["stamps_not_replaced"] = len(result.dropped)
        row["failed"] = not_written(doc, *found_labels(row), STEP_FIND)
    except wide_annotate.NotPlaced as problem:
        usage.update(problem.usage)
        row["failed"] = str(problem)
    except Rejected as problem:
        row["failed"] = str(problem)
    return {**row, "usage": dict(usage)}


def find(client: anthropic.Anthropic, docs_path: Path, sheets_path: Path, out: Path, workers: int) -> dict:
    """Step 3 on a set of old documents (see the module text): write <out>/docs.jsonl, failed.jsonl and find_report.json; return the
    report. Raise before any call when a document has no sheet in `sheets_path` or when a sheet id stands twice there."""
    check_types([*CHANGED_TYPE.items(), (taxonomy.ENTITY[UNION_TYPE].label_class, UNION_TYPE)])
    docs, ready = old_documents(docs_path, out, STEP_FIND, ([1, 2],))
    sheets: dict[str, WideSheet] = {}
    for sheet in v1_sheets(sheets_path):
        if sheet.id in sheets:
            raise ValueError(f"{sheets_path}: two sheets have the id {sheet.id}")
        sheets[sheet.id] = sheet
    missing = [doc.id for doc in docs if doc.id not in sheets]
    if missing:
        raise ValueError(f"{sheets_path}: no sheet for {len(missing)} of {len(docs)} documents: {', '.join(missing[:5])}")
    prompts = {"find_prompt_sha": prompt_sha(wide_annotate.SYSTEM, DECISION_SYSTEM, CLASS_CHECK_HEAD, CLASS_CHECK_RULES), "kind_prompt_sha": wide_kind_model.PROMPT_SHA}

    def job(doc: Doc) -> dict:
        if doc.id in ready:
            return found_row(client, doc, sheets[doc.id])
        return {"added": [], "on_a_span": [], "changed": [], "candidates": 0, "stamps_not_replaced": 0, "failed": not_at_step_2(doc), "usage": {}}

    rows = rows_of(out / "found.jsonl", docs, prompts, job, workers)
    written, added, changed = [], [], []
    for doc in docs:
        row = rows[doc.id]
        if row["failed"]:
            written.append(doc)
            continue
        written.append(with_labels(doc, *found_labels(row), STEP_FIND))
        added += [(doc, entry["label"], entry["type"]) for entry in row["added"]]
        changed += [(doc, f"{entry['from']} -> {entry['label']}", entry["type"]) for entry in row["changed"]]
    changes = totals(changed)
    report = {
        **run_report(docs, rows), **prompts,
        "additions": totals(added),
        "class_changes": {"candidates": sum(rows[doc.id]["candidates"] for doc in docs), "total": changes["total"], "per_change": changes["per_class"],
                          **{key: changes[key] for key in ("per_entity_type", "per_language", "per_source_set")}},
        "additions_on_a_span": sum(len(rows[doc.id]["on_a_span"]) for doc in docs),
        "stamps_not_replaced": sum(rows[doc.id]["stamps_not_replaced"] for doc in docs),
    }
    write_step(out, "find_report.json", docs, written, rows, report)
    return report


def sweep_candidates(doc: Doc) -> list[tuple[Span, str]]:
    """The candidates of step 4 in one old document, numbered, each with its pattern name: the hits of closed_patterns.hits, and the spans
    of the sheet that are REFERENCE_NUMBER after a word of HEALTH_NUMBER_CUE in a document of the domains health and pharmacy
    (REFERENCE_PATTERN). Where two hits overlap, the one that starts first stays, and of two with one start the longer one."""
    places = list(closed_patterns.hits(doc.text, doc.spans))
    if doc.meta["domain"] in HEALTH_DOMAINS:
        places += [(span.start, span.end, REFERENCE_PATTERN) for span, source in zip(doc.spans, doc.meta["span_sources"], strict=True)
                   if span.label == REFERENCE_CLASS and source == "sheet" and after_cue(doc.text, span, HEALTH_NUMBER_CUE)]
    kept: list[tuple[int, int, str]] = []
    for place in sorted(places, key=lambda place: (place[0], -place[1])):
        if not kept or kept[-1][1] <= place[0]:
            kept.append(place)
    return list(zip(numbered([(start, end) for start, end, _ in kept]), [name for _, _, name in kept], strict=True))


def swept_type(doc: Doc, start: int, end: int, name: str, pattern: str) -> str:
    """The entity type of a new span of step 4: the type of its class (SWEEP_TYPE), the type of a patient record id, or for a code the
    type of its shape where wide_kinds knows it (an ICD-10 code is a diagnosis_code)."""
    if (pattern, name) in PATTERN_TYPE:
        return PATTERN_TYPE[pattern, name]
    shape = wide_kinds.code_shape(doc.text, Span(start, end, "HEALTH")) if name == "MEDICAL_CODE" else None
    return shape or SWEEP_TYPE[name]


def swept_labels(doc: Doc, row: dict) -> tuple[dict[Span, str], dict[Span, tuple[str, str]]]:
    """The labels of a row of step 4 as with_labels takes them: a new span for each hit with a class, and the reference numbers of
    the document that get the class of a health number."""
    labelled = [entry for entry in row["decided"] if entry["label"] != "NONE"]
    return ({Span(entry["start"], entry["end"], entry["label"]): swept_type(doc, entry["start"], entry["end"], entry["label"], entry["pattern"])
             for entry in labelled if entry["pattern"] != REFERENCE_PATTERN},
            {Span(entry["start"], entry["end"], REFERENCE_CLASS): (entry["label"], SWEEP_TYPE[entry["label"]])
             for entry in labelled if entry["pattern"] == REFERENCE_PATTERN})


def swept_row(client: anthropic.Anthropic, doc: Doc) -> dict:
    """What step 4 decides in one old document, as the part of its row: each candidate with its pattern and its class ("NONE" for no
    label; None when the document failed), the reason when the document stays as it is, and the token usage. No candidate: no call.
    A candidate can only get a class of its pattern (PATTERN_CLASSES)."""
    candidates = sweep_candidates(doc)
    decided: dict[Span, str | None] = {candidate: "NONE" for candidate, _ in candidates}
    usage, failed = Counter(), None
    if candidates:
        today = {candidate: REFERENCE_CLASS for candidate, pattern in candidates if pattern == REFERENCE_PATTERN}
        allowed = {candidate: PATTERN_CLASSES[pattern] for candidate, pattern in candidates}
        try:
            given, used = decide(client, SWEEP_HEAD, SWEEP_RULES, doc, today, allowed, SWEEP_CLASSES)
            usage.update(used)
            decided |= given
        except wide_annotate.NotPlaced as problem:
            usage.update(problem.usage)
            failed = str(problem)
        except Rejected as problem:
            failed = str(problem)
    row = {"decided": [{"start": candidate.start, "end": candidate.end, "pattern": pattern, "label": decided[candidate]} for candidate, pattern in candidates]}
    failed = failed or not_written(doc, *swept_labels(doc, row), STEP_SWEEP)
    if failed:
        row = {"decided": [{**entry, "label": None} for entry in row["decided"]]}
    return {**row, "failed": failed, "usage": dict(usage)}


def sweep(client: anthropic.Anthropic, docs_path: Path, out: Path, workers: int) -> dict:
    """Step 4 on a set of old documents (see the module text): write <out>/docs.jsonl, failed.jsonl and sweep_report.json; return the report."""
    check_types([*SWEEP_TYPE.items(), *((name, kind) for (_, name), kind in PATTERN_TYPE.items())])
    if unknown := sorted(set(closed_patterns.PATTERN_NAMES) - set(PATTERN_CLASSES)):
        raise ValueError(f"closed_patterns has patterns without a class in PATTERN_CLASSES: {', '.join(unknown)}")
    docs, ready = old_documents(docs_path, out, STEP_SWEEP, ([1, 2], [1, 2, STEP_FIND]))
    prompts = {"sweep_prompt_sha": prompt_sha(DECISION_SYSTEM, SWEEP_HEAD, SWEEP_RULES)}
    rows = rows_of(out / "swept.jsonl", docs, prompts,
                   lambda doc: swept_row(client, doc) if doc.id in ready else {"decided": [], "failed": not_at_step_2(doc), "usage": {}}, workers)
    written = []
    hits: Counter = Counter()
    decisions: dict[str, Counter] = {}
    new_spans: Counter = Counter()
    moved = 0
    for doc in docs:
        row = rows[doc.id]
        for entry in row["decided"]:
            hits[entry["pattern"]] += 1
            if entry["label"] is not None:
                decisions.setdefault(entry["pattern"], Counter())[entry["label"]] += 1
        if row["failed"]:
            written.append(doc)
            continue
        added, changed = swept_labels(doc, row)
        written.append(with_labels(doc, added, changed, STEP_SWEEP))
        new_spans.update(span.label for span in added)
        moved += len(changed)
    report = {
        **run_report(docs, rows), **prompts,
        "documents_with_a_candidate": sum(bool(rows[doc.id]["decided"]) for doc in docs),
        "per_pattern": {name: {"hits": count, "decisions": dict(sorted(decisions.get(name, {}).items()))} for name, count in sorted(hits.items())},
        "new_spans_per_class": dict(sorted(new_spans.items())),
        "moved_reference_numbers": moved,
    }
    write_step(out, "sweep_report.json", docs, written, rows, report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("apply", help="v2 labels for a v1 docs.jsonl, by code (step 1; step 2 with --kinds)")
    command.add_argument("--docs", type=Path, required=True, help="docs.jsonl of label space v1")
    command.add_argument("--out", type=Path, required=True, help="new folder for docs.jsonl and manifest.json")
    command.add_argument("--kinds", type=Path, help="kinds.jsonl of wide_kind_model for the same documents (step 2)")
    command = commands.add_parser("find", help="step 3: one find pass over old documents of step 2; it adds spans (model calls)")
    command.add_argument("--docs", type=Path, required=True, help="docs.jsonl of old documents with v2 labels after step 2")
    command.add_argument("--sheets", type=Path, required=True, help="the v1 sheets.jsonl of these documents")
    command.add_argument("--out", type=Path, required=True, help="folder for found.jsonl, docs.jsonl, failed.jsonl and find_report.json; a folder with rows is continued")
    command.add_argument("--workers", type=int, required=True, help="documents at the same time")
    command = commands.add_parser("sweep", help="step 4: the closed values that the old writer wrote itself (model calls)")
    command.add_argument("--docs", type=Path, required=True, help="docs.jsonl of old documents with v2 labels after step 2 or step 3")
    command.add_argument("--out", type=Path, required=True, help="folder for swept.jsonl, docs.jsonl, failed.jsonl and sweep_report.json; a folder with rows is continued")
    command.add_argument("--workers", type=int, required=True, help="documents at the same time")
    args = parser.parse_args()
    if args.command == "apply":
        manifest = apply(args.docs, args.out, args.kinds)
        summary = {key: manifest[key] for key in ("input", "documents_per_steps", "residual_spans", "spans_per_rule", "spans_per_v2_class")}
    else:
        client = anthropic.Anthropic(max_retries=6)
        report = find(client, args.docs, args.sheets, args.out, args.workers) if args.command == "find" else sweep(client, args.docs, args.out, args.workers)
        summary = {**{key: value for key, value in report.items() if key != "failed"}, "failed_documents": len(report["failed"])}
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
