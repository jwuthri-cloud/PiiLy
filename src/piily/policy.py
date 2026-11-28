"""Label policy: the three label spaces, and which kinds of text must be masked.

Label space "v0" (the eight old test sets, data/synth/train_v0): 16 labels.
MUST_MASK labels are scored: leaving one unmasked is a miss.
OPTIONAL labels are not scored in either direction: a detector is neither rewarded nor
punished for masking them. Datasets disagree on these (company names, cities, plain
dates), so scoring them would measure label conventions, not detector quality.

Label space "v1" (the wide generator until build round 4): 56 classes. The table is frozen: model folders and
prediction files that exist name its classes (GOVERNMENT_ID, HEALTH), and their scores must not change.
Label space "v2" (the wide generator from build round 5): 70 classes. 54 classes of v1 stay. GOVERNMENT_ID and
HEALTH are split and four classes give a part of their values to a new class: V1_PARENT names the v1 class of each
of the 16 new classes, and from_v1() turns v1 class names into v2 classes.
A v1 or v2 document has meta["label_space"]; its span labels are class names; meta["span_types"] holds one entity
type id per span; meta["annotated_classes"] lists the annotated classes that are complete in the document. A v2
document also has meta["span_sources"] and may have meta["relabel"] and meta["no_label"] (see check_doc).
The class tables are a copy of piily.synth.taxonomy, so that inference does not import piily.synth
(tests/test_joint_plumbing.py fails when the v2 table and the taxonomy differ).

Mask policies (a policy is a set of classes; a model masks a token when the summed probability of the
classes of the policy passes its threshold, see detectors.piily_local):
    legacy    the classes whose legacy label is in MUST_MASK. Spans come out with the legacy label. It scores
              a model on the old test sets. A new v2 class has the legacy label of its v1 parent, so the policy
              masks the same values in v1 and in v2.
    default   the classes that the product masks by default. v1: the direct tier without BANK_ROUTING_CODE.
              v2: the direct tier and COMPANY_ID (the product masks company data; ORGANIZATION stays visible).
    all       every class. It measures how well a class outside the default policy is found. It masks what
              "default" masks, with the same labels, and more.
For a v0 model the three policies are the ten MUST_MASK labels.
A v2 model also has the mask lists of PRESETS (secrets, gdpr_art9, ...): the product masks by one of them when the
user picks it. A preset is aligned with the rule in its name; it does not make a text compliant with that rule.
A policy fits one label space of gold documents (SCORED_POLICIES): "legacy" gives v0 labels for a v0 set,
"default" and "all" give class names for a v1 or v2 set. Another pair is an error (check_policy), not a score.
A preset is never scored.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import replace
from types import MappingProxyType
from typing import NamedTuple

from .types import Doc, Span

MUST_MASK = frozenset({
    "PERSON",         # names of people, also a first name or surname alone
    "EMAIL",
    "PHONE",
    "ADDRESS",        # street-level address, with its postal code and city when written together
    "ID_NUMBER",      # government, tax, health, passport, licence, vehicle and customer identifiers
    "FINANCIAL",      # card, IBAN, bank account, crypto wallet
    "DATE_OF_BIRTH",
    "USERNAME",       # login or handle of a person
    "IP_ADDRESS",     # also MAC address and device identifier
    "SECRET",         # password, API key, token, PIN
})

OPTIONAL = frozenset({
    "ORG",            # company or institution
    "LOCATION",       # city, region or country written alone
    "DATE",           # a date or time that is not a date of birth
    "URL",
    "AGE",
    "OTHER",          # any other annotated span: job title, nationality, amount, and so on
})

LABELS = MUST_MASK | OPTIONAL

V0, V1, V2 = "v0", "v1", "v2"
LABEL_SPACES = (V0, V1, V2)
POLICY_NAMES = ("legacy", "default", "all")
SCORED_POLICIES = {V0: ("legacy",), V1: ("default", "all"), V2: ("default", "all")}  # label space of the gold documents -> the mask policies that fit it
SPAN_SOURCES = ("sheet", "annotator")  # meta["span_sources"] of a v2 document: the value sheet, or the annotator pass
REMAP_STEPS = (1, 2, 3, 4)  # meta["relabel"]["steps"] of an old document: 1 code, 2 kinds, 3 find, 4 sweep (piily.synth.wide_remap)
_CLASS_META = ("label_space", "span_types", "span_sources", "annotated_classes", "relabel", "no_label")  # the meta keys that a v0 document does not have


class WideClass(NamedTuple):
    name: str
    tier: str  # direct, sensitive or context (see piily.synth.taxonomy)
    legacy_label: str  # the v0 label of the class
    masked: bool  # the product masks the class by default
    annotated: bool  # the labels of the class come from the annotator pass (meta["annotated_classes"])


_V1_CLASSES = (  # frozen: stored model folders and prediction files name these 56 classes
    # ---- direct ----
    WideClass("PERSON_NAME", "direct", "PERSON", True, False),
    WideClass("DATE_OF_BIRTH", "direct", "DATE_OF_BIRTH", True, False),
    WideClass("EMAIL", "direct", "EMAIL", True, False),
    WideClass("PHONE", "direct", "PHONE", True, False),
    WideClass("STREET_ADDRESS", "direct", "ADDRESS", True, False),
    WideClass("POSTAL_CODE", "direct", "ADDRESS", True, False),
    WideClass("GOVERNMENT_ID", "direct", "ID_NUMBER", True, False),
    WideClass("HEALTH_ID", "direct", "ID_NUMBER", True, False),
    WideClass("PASSPORT_NUMBER", "direct", "ID_NUMBER", True, False),
    WideClass("DRIVING_LICENCE_NUMBER", "direct", "ID_NUMBER", True, False),
    WideClass("RESIDENCE_PERMIT", "direct", "ID_NUMBER", True, False),
    WideClass("PROFESSIONAL_LICENCE", "direct", "ID_NUMBER", True, False),
    WideClass("VEHICLE_ID", "direct", "ID_NUMBER", True, False),
    WideClass("CUSTOMER_ID", "direct", "ID_NUMBER", True, False),
    WideClass("EMPLOYEE_STUDENT_ID", "direct", "ID_NUMBER", True, False),
    WideClass("PROPERTY_ID", "direct", "OTHER", True, False),
    WideClass("BANK_ACCOUNT", "direct", "FINANCIAL", True, False),
    WideClass("BANK_ROUTING_CODE", "direct", "FINANCIAL", False, False),
    WideClass("PAYMENT_CARD", "direct", "FINANCIAL", True, False),
    WideClass("CARD_SECURITY_CODE", "direct", "FINANCIAL", True, False),
    WideClass("CARD_EXPIRY", "direct", "DATE", True, False),
    WideClass("CRYPTO_WALLET", "direct", "FINANCIAL", True, False),
    WideClass("USERNAME", "direct", "USERNAME", True, False),
    WideClass("PROFILE_URL", "direct", "URL", True, False),
    WideClass("IP_ADDRESS", "direct", "IP_ADDRESS", True, False),
    WideClass("DEVICE_ID", "direct", "IP_ADDRESS", True, False),
    WideClass("ONLINE_ID", "direct", "OTHER", True, False),
    WideClass("GEO_COORDINATES", "direct", "LOCATION", True, False),
    WideClass("PASSWORD", "direct", "SECRET", True, False),
    WideClass("PIN_OR_CODE", "direct", "SECRET", True, False),
    WideClass("API_KEY_TOKEN", "direct", "SECRET", True, False),
    WideClass("PRIVATE_KEY", "direct", "SECRET", True, False),
    # ---- sensitive ----
    WideClass("AGE", "sensitive", "AGE", False, True),
    WideClass("GENDER", "sensitive", "OTHER", False, True),
    WideClass("NATIONALITY", "sensitive", "OTHER", False, True),
    WideClass("MARITAL_STATUS", "sensitive", "OTHER", False, True),
    WideClass("OCCUPATION", "sensitive", "OTHER", False, True),
    WideClass("EDUCATION", "sensitive", "OTHER", False, True),
    WideClass("INCOME", "sensitive", "OTHER", False, True),
    WideClass("PHYSICAL_DESCRIPTION", "sensitive", "OTHER", False, True),
    WideClass("ETHNICITY", "sensitive", "OTHER", False, True),
    WideClass("RELIGION", "sensitive", "OTHER", False, True),
    WideClass("POLITICAL_OR_UNION", "sensitive", "OTHER", False, True),
    WideClass("SEXUAL_ORIENTATION", "sensitive", "OTHER", False, True),
    WideClass("HEALTH", "sensitive", "OTHER", False, True),
    WideClass("CRIMINAL_RECORD", "sensitive", "OTHER", False, True),
    # ---- context ----
    WideClass("ORGANIZATION", "context", "ORG", False, True),
    WideClass("LOCATION", "context", "LOCATION", False, True),
    WideClass("DATE", "context", "DATE", False, True),
    WideClass("AMOUNT", "context", "OTHER", False, True),
    WideClass("URL", "context", "URL", False, False),
    WideClass("COMPANY_ID", "context", "OTHER", False, False),
    WideClass("REFERENCE_NUMBER", "context", "OTHER", False, False),
    WideClass("CASE_NUMBER", "context", "OTHER", False, False),
    WideClass("HOSTNAME", "context", "OTHER", False, False),
    WideClass("PARTIAL_IDENTIFIER", "context", "OTHER", False, False),
)

V1_PARENT = {  # a class that v2 adds -> the v1 class that held its values
    "NATIONAL_ID": "GOVERNMENT_ID",
    "TAX_ID": "GOVERNMENT_ID",
    "SOCIAL_SECURITY_NUMBER": "GOVERNMENT_ID",
    "BIOMETRIC_ID": "CUSTOMER_ID",
    "TRAVEL_BOOKING_REFERENCE": "REFERENCE_NUMBER",
    "PLACE_OF_BIRTH": "LOCATION",
    "HEALTH_CONDITION": "HEALTH",
    "MEDICATION": "HEALTH",
    "MEDICAL_PROCEDURE": "HEALTH",
    "MEDICAL_TEST_RESULT": "HEALTH",
    "MEDICAL_CODE": "HEALTH",
    "GENETIC_DATA": "HEALTH",
    "MENTAL_HEALTH": "HEALTH",
    "SUBSTANCE_USE": "HEALTH",
    "REGION_OR_COUNTRY": "LOCATION",
    "TIMESTAMP": "DATE",
}
_SPLIT_IN_V2 = ("GOVERNMENT_ID", "HEALTH")  # the v1 classes that v2 does not have
_NEW_IN_V2 = {  # class -> (tier, annotated). PLACE_OF_BIRTH is direct and annotated; MEDICAL_CODE is sensitive and closed.
    "NATIONAL_ID": ("direct", False),
    "TAX_ID": ("direct", False),
    "SOCIAL_SECURITY_NUMBER": ("direct", False),
    "BIOMETRIC_ID": ("direct", False),
    "TRAVEL_BOOKING_REFERENCE": ("direct", False),
    "PLACE_OF_BIRTH": ("direct", True),
    "HEALTH_CONDITION": ("sensitive", True),
    "MEDICATION": ("sensitive", True),
    "MEDICAL_PROCEDURE": ("sensitive", True),
    "MEDICAL_TEST_RESULT": ("sensitive", True),
    "MEDICAL_CODE": ("sensitive", False),
    "GENETIC_DATA": ("sensitive", True),
    "MENTAL_HEALTH": ("sensitive", True),
    "SUBSTANCE_USE": ("sensitive", True),
    "REGION_OR_COUNTRY": ("context", True),
    "TIMESTAMP": ("context", True),
}


def _v2_classes() -> tuple[WideClass, ...]:
    """The 70 rows of v2: the 54 rows of v1 that stay, then the 16 new rows, each with the legacy label of its v1 parent.

    The default mask of v2 is a rule, not a copy of v1: every direct class and COMPANY_ID.
    """
    v1 = {wide.name: wide for wide in _V1_CLASSES}
    stay = [wide for wide in _V1_CLASSES if wide.name not in _SPLIT_IN_V2]
    new = [WideClass(name, tier, v1[V1_PARENT[name]].legacy_label, False, annotated) for name, (tier, annotated) in _NEW_IN_V2.items()]
    return tuple(wide._replace(masked=wide.tier == "direct" or wide.name == "COMPANY_ID") for wide in stay + new)


_CLASSES: dict[str, Mapping[str, WideClass]] = {
    space: MappingProxyType({wide.name: wide for wide in rows}) for space, rows in ((V1, _V1_CLASSES), (V2, _v2_classes()))
}
_ANNOTATED = {space: frozenset(name for name, wide in table.items() if wide.annotated) for space, table in _CLASSES.items()}
_DEFAULT = {space: frozenset(name for name, wide in table.items() if wide.masked) for space, table in _CLASSES.items()}
_HEALTH = tuple(name for name, parent in V1_PARENT.items() if parent == "HEALTH")  # the 8 health classes of v2
PRESETS = {name: sorted(members) for name, members in {  # mask lists of a v2 model that the product offers by name; none is scored
    "secrets": ("PASSWORD", "PIN_OR_CODE", "API_KEY_TOKEN", "PRIVATE_KEY", "CARD_SECURITY_CODE"),
    "gdpr_art9": ("ETHNICITY", "POLITICAL_OR_UNION", "RELIGION", "SEXUAL_ORIENTATION", "BIOMETRIC_ID", "PHYSICAL_DESCRIPTION", *_HEALTH),
    "gdpr_art10": ("CRIMINAL_RECORD",),
    "hipaa_safe_harbor": (*_DEFAULT[V2], "LOCATION", "DATE", "TIMESTAMP", "AGE", "URL", "CASE_NUMBER", "REFERENCE_NUMBER", "PARTIAL_IDENTIFIER", "ORGANIZATION"),
    "pci_cardholder": ("PAYMENT_CARD", "PERSON_NAME", "CARD_EXPIRY"),
    "pci_sad": ("CARD_SECURITY_CODE", "PIN_OR_CODE", "PAYMENT_CARD"),
    "ccpa_sensitive": ("SOCIAL_SECURITY_NUMBER", "NATIONAL_ID", "TAX_ID", "DRIVING_LICENCE_NUMBER", "PASSPORT_NUMBER", "PARTIAL_IDENTIFIER", "USERNAME",
                       "BANK_ACCOUNT", "PAYMENT_CARD", "CARD_SECURITY_CODE", "PIN_OR_CODE", "PASSWORD", "API_KEY_TOKEN", "PRIVATE_KEY", "GEO_COORDINATES",
                       "ETHNICITY", "NATIONALITY", "RELIGION", "POLITICAL_OR_UNION", "BIOMETRIC_ID", "SEXUAL_ORIENTATION", *_HEALTH),
    "mental_health_topic": ("MENTAL_HEALTH", "MEDICATION", "MEDICAL_CODE", "MEDICAL_TEST_RESULT"),
    "substance_use_topic": ("SUBSTANCE_USE", "MEDICATION", "MEDICAL_CODE"),
    "sensitive_services": ("MENTAL_HEALTH", "SUBSTANCE_USE", "HEALTH_CONDITION", "MEDICATION", "MEDICAL_CODE", "MEDICAL_PROCEDURE"),
}.items()}


def classes(space: str) -> Mapping[str, WideClass]:
    """Class name -> its row, for a label space with classes (v1 or v2), in the order of the table. Read-only."""
    if space not in _CLASSES:
        raise ValueError(f"the label space {space!r} has no class table")
    return _CLASSES[space]


def annotated_classes(space: str) -> frozenset[str]:
    """The classes of a label space whose labels come from the annotator pass."""
    classes(space)
    return _ANNOTATED[space]


def to_legacy(class_name: str, space: str) -> str:
    """The v0 label of a class of this label space."""
    table = classes(space)
    if class_name not in table:
        raise ValueError(f"unknown class {class_name!r} of the label space {space}")
    return table[class_name].legacy_label


def from_v1(names: Iterable[str]) -> list[str]:
    """The v2 classes that hold the values of these v1 classes: for each name the class itself if v2 has it, then the classes split from it."""
    found: list[str] = []
    for name in names:
        if name not in _CLASSES[V1]:
            raise ValueError(f"unknown v1 class {name!r}")
        found += [new for new in _CLASSES[V2] if new == name or V1_PARENT.get(new) == name]
    return found


def label_space(doc: Doc) -> str:
    """The label space of a document: meta["label_space"] ("v1" or "v2", written by the wide generator), "v0" for a document without it."""
    space = doc.meta.get("label_space", V0)
    if space not in LABEL_SPACES:
        raise ValueError(f"{doc.source}/{doc.id}: unknown label space {space!r}")
    return space


def trained_labels(space: str) -> list[str]:
    """The labels a model of this label space has tags for: the ten MUST_MASK labels (v0), the 56 classes (v1) or the 70 classes (v2), sorted."""
    return sorted(MUST_MASK if space == V0 else classes(space))


def policies(space: str) -> dict[str, list[str]]:
    """Policy name -> its classes, sorted, for a model of this label space. A v2 model has the presets after the three policies."""
    if space == V0:
        return {name: sorted(MUST_MASK) for name in POLICY_NAMES}
    table = classes(space)
    if space == V1:
        return {"legacy": sorted(name for name, wide in table.items() if wide.legacy_label in MUST_MASK), "default": sorted(_DEFAULT[V1]), "all": sorted(table)}
    # the legacy policy of v2 is the one of v1 under the new class names: it cannot mask another set of values
    return {"legacy": sorted(from_v1(policies(V1)["legacy"])), "default": sorted(_DEFAULT[V2]), "all": sorted(table),
            **{name: list(members) for name, members in PRESETS.items()}}


def check_policy(policy: str, space: str) -> None:
    """Raise if predictions made with this mask policy cannot be scored on gold documents of this label space.

    "legacy" on a v1 or v2 set would count the classes that only the default policy masks as misses. "default" and
    "all" on a v0 set give class names, and scoring drops the spans whose name is not a v0 label. A preset is a
    mask list of the product: no score is defined for it.
    """
    if policy not in SCORED_POLICIES[space]:
        fitting = " or ".join(repr(name) for name in SCORED_POLICIES[space])
        raise ValueError(f"the mask policy {policy!r} does not fit a data set of the label space {space}: use {fitting}")


def _check_v1_meta(doc: Doc, name: str) -> None:
    span_types, annotated = doc.meta.get("span_types"), doc.meta.get("annotated_classes")
    if not isinstance(span_types, list) or len(span_types) != len(doc.spans):
        raise ValueError(f"{name}: meta['span_types'] must be a list with one entry for each of the {len(doc.spans)} spans")
    if not isinstance(annotated, list) or not set(annotated) <= _ANNOTATED[V1]:
        raise ValueError(f"{name}: meta['annotated_classes'] must be a list of annotated classes, not {annotated!r}")


def _check_relabel(relabel: object, name: str) -> None:
    """Raise if meta["relabel"] of an old document is not {"from": "v1", "steps": [1, ...], "residual": n}."""
    steps, residual = (relabel.get("steps"), relabel.get("residual")) if isinstance(relabel, dict) else (None, None)
    rising = isinstance(steps, list) and steps[:1] == [1] and set(steps) <= set(REMAP_STEPS) and steps == sorted(set(steps))
    if not rising or relabel.get("from") != V1 or not isinstance(residual, int) or residual < 0:
        raise ValueError(f"{name}: meta['relabel'] must be {{'from': 'v1', 'steps': a rising list of {REMAP_STEPS} that starts with 1, "
                         f"'residual': a count}}, not {relabel!r}")


def _check_v2_meta(doc: Doc, name: str) -> None:
    """Raise if the meta of a v2 document breaks its format. The span labels are checked before."""
    meta, n_spans = doc.meta, len(doc.spans)
    span_types, sources, annotated, relabel = meta.get("span_types"), meta.get("span_sources"), meta.get("annotated_classes"), meta.get("relabel")
    if not isinstance(span_types, list) or len(span_types) != n_spans or not all(isinstance(type_id, str) for type_id in span_types):
        raise ValueError(f"{name}: meta['span_types'] must be a list with one entity type id for each of the {n_spans} spans")
    if not isinstance(sources, list) or len(sources) != n_spans or not set(sources) <= set(SPAN_SOURCES):
        raise ValueError(f"{name}: meta['span_sources'] must be a list with one of {SPAN_SOURCES} for each of the {n_spans} spans")
    if not isinstance(annotated, list) or not set(annotated) <= _ANNOTATED[V2]:
        raise ValueError(f"{name}: meta['annotated_classes'] must be a list of annotated classes, not {annotated!r}")
    if relabel is not None:
        _check_relabel(relabel, name)
    if "" in span_types and (relabel is None or relabel["steps"] != [1]):
        raise ValueError(f"{name}: a span without an entity type: only an old document after remap step 1 alone may have one")
    for span, source in zip(sorted(doc.spans), sources, strict=True):  # the types and the sources follow the sorted spans
        if source == "annotator" and not _CLASSES[V2][span.label].annotated and relabel is None:
            raise ValueError(f"{name}: span {span} of the closed class {span.label} comes from the annotator pass: only an old document may have one")
    no_label = meta.get("no_label", [])
    if not isinstance(no_label, list):
        raise ValueError(f"{name}: meta['no_label'] must be a list of [start, end, kind], not {no_label!r}")
    for entry in no_label:
        if not (isinstance(entry, list) and len(entry) == 3 and isinstance(entry[2], str) and 0 <= entry[0] < entry[1] <= len(doc.text)):
            raise ValueError(f"{name}: meta['no_label'] must be a list of [start, end, kind] inside the text, not {entry!r}")
        if hit := next((span for span in doc.spans if span.start < entry[1] and entry[0] < span.end), None):
            raise ValueError(f"{name}: span {hit} overlaps the no_label entry {entry}")


def check_doc(doc: Doc) -> None:
    """Raise if a document breaks the data format of its label space.

    v1: meta["span_types"] has one entry per span, meta["annotated_classes"] lists annotated classes of v1.
    v2: meta["span_types"] and meta["span_sources"] ("sheet" or "annotator") have one entry per sorted span;
    meta["annotated_classes"] lists annotated classes of v2; no span overlaps an entry [start, end, kind] of
    meta["no_label"] (a look-alike of a sheet value that has no label). An old document (v1 labels turned into v2
    by piily.synth.wide_remap) has meta["relabel"] = {"from": "v1", "steps": [1, ...], "residual": n}. Only an old
    document may hold a span of a closed class that comes from the annotator pass, and only after remap step 1
    alone (steps == [1]) may a span have no entity type ("").
    """
    name = f"{doc.source}/{doc.id}"
    space = label_space(doc)
    labels = LABELS if space == V0 else _CLASSES[space].keys()
    for span in doc.spans:
        if span.label not in labels:
            raise ValueError(f"{name}: unknown label {span.label!r}")
        if not 0 <= span.start < span.end <= len(doc.text):
            raise ValueError(f"{name}: span {span} is outside the text (length {len(doc.text)})")
        if doc.text[span.start].isspace() or doc.text[span.end - 1].isspace():
            raise ValueError(f"{name}: span {span} starts or ends on white space")
    if space == V1:
        _check_v1_meta(doc, name)
    elif space == V2:
        _check_v2_meta(doc, name)


def legacy_doc(doc: Doc, space: str) -> Doc:
    """The document of this label space with v0 labels: each class gives its legacy label and the meta keys of the classes are dropped.

    A v0 document is returned as it is. A document of another label space than `space` is an error.
    """
    if label_space(doc) != space:
        raise ValueError(f"{doc.source}/{doc.id} is a document of the label space {label_space(doc)}, not {space}")
    if space == V0:
        return doc
    meta = {key: value for key, value in doc.meta.items() if key not in _CLASS_META}
    return replace(doc, spans=[Span(span.start, span.end, to_legacy(span.label, space)) for span in doc.spans], meta=meta)


_MASKS = {V0: MUST_MASK, **{space: MUST_MASK | default for space, default in _DEFAULT.items()}}


def masked_spans(predicted: list[Span], space: str = V0) -> list[Span]:
    """The predicted spans that count as masks when a document of this label space is scored.

    v0: the MUST_MASK labels. v1, v2: the classes of the default policy of the space, and the MUST_MASK labels of a
    detector that gives v0 labels (no label has two meanings: a name that is both a class and a v0 label is masked in
    both or in none).
    """
    return [span for span in predicted if span.label in _MASKS[space]]
