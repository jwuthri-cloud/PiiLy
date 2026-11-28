import pytest

from piily import policy
from piily.policy import LABELS, MUST_MASK, OPTIONAL, check_doc
from piily.types import Doc, Span

V0, V1, V2 = "v0", "v1", "v2"
TEXT = "Call Ana Diaz at Acme on 555 0101 now."
#       0123456789012345678901234567890123456

# The v1 table as it stood when the first v1 model was trained: (name, tier, legacy label, masked by default, annotated).
# Stored model folders and prediction files name these classes, so a change here changes old scores.
V1_ROWS = [
    ("PERSON_NAME", "direct", "PERSON", True, False),
    ("DATE_OF_BIRTH", "direct", "DATE_OF_BIRTH", True, False),
    ("EMAIL", "direct", "EMAIL", True, False),
    ("PHONE", "direct", "PHONE", True, False),
    ("STREET_ADDRESS", "direct", "ADDRESS", True, False),
    ("POSTAL_CODE", "direct", "ADDRESS", True, False),
    ("GOVERNMENT_ID", "direct", "ID_NUMBER", True, False),
    ("HEALTH_ID", "direct", "ID_NUMBER", True, False),
    ("PASSPORT_NUMBER", "direct", "ID_NUMBER", True, False),
    ("DRIVING_LICENCE_NUMBER", "direct", "ID_NUMBER", True, False),
    ("RESIDENCE_PERMIT", "direct", "ID_NUMBER", True, False),
    ("PROFESSIONAL_LICENCE", "direct", "ID_NUMBER", True, False),
    ("VEHICLE_ID", "direct", "ID_NUMBER", True, False),
    ("CUSTOMER_ID", "direct", "ID_NUMBER", True, False),
    ("EMPLOYEE_STUDENT_ID", "direct", "ID_NUMBER", True, False),
    ("PROPERTY_ID", "direct", "OTHER", True, False),
    ("BANK_ACCOUNT", "direct", "FINANCIAL", True, False),
    ("BANK_ROUTING_CODE", "direct", "FINANCIAL", False, False),
    ("PAYMENT_CARD", "direct", "FINANCIAL", True, False),
    ("CARD_SECURITY_CODE", "direct", "FINANCIAL", True, False),
    ("CARD_EXPIRY", "direct", "DATE", True, False),
    ("CRYPTO_WALLET", "direct", "FINANCIAL", True, False),
    ("USERNAME", "direct", "USERNAME", True, False),
    ("PROFILE_URL", "direct", "URL", True, False),
    ("IP_ADDRESS", "direct", "IP_ADDRESS", True, False),
    ("DEVICE_ID", "direct", "IP_ADDRESS", True, False),
    ("ONLINE_ID", "direct", "OTHER", True, False),
    ("GEO_COORDINATES", "direct", "LOCATION", True, False),
    ("PASSWORD", "direct", "SECRET", True, False),
    ("PIN_OR_CODE", "direct", "SECRET", True, False),
    ("API_KEY_TOKEN", "direct", "SECRET", True, False),
    ("PRIVATE_KEY", "direct", "SECRET", True, False),
    ("AGE", "sensitive", "AGE", False, True),
    ("GENDER", "sensitive", "OTHER", False, True),
    ("NATIONALITY", "sensitive", "OTHER", False, True),
    ("MARITAL_STATUS", "sensitive", "OTHER", False, True),
    ("OCCUPATION", "sensitive", "OTHER", False, True),
    ("EDUCATION", "sensitive", "OTHER", False, True),
    ("INCOME", "sensitive", "OTHER", False, True),
    ("PHYSICAL_DESCRIPTION", "sensitive", "OTHER", False, True),
    ("ETHNICITY", "sensitive", "OTHER", False, True),
    ("RELIGION", "sensitive", "OTHER", False, True),
    ("POLITICAL_OR_UNION", "sensitive", "OTHER", False, True),
    ("SEXUAL_ORIENTATION", "sensitive", "OTHER", False, True),
    ("HEALTH", "sensitive", "OTHER", False, True),
    ("CRIMINAL_RECORD", "sensitive", "OTHER", False, True),
    ("ORGANIZATION", "context", "ORG", False, True),
    ("LOCATION", "context", "LOCATION", False, True),
    ("DATE", "context", "DATE", False, True),
    ("AMOUNT", "context", "OTHER", False, True),
    ("URL", "context", "URL", False, False),
    ("COMPANY_ID", "context", "OTHER", False, False),
    ("REFERENCE_NUMBER", "context", "OTHER", False, False),
    ("CASE_NUMBER", "context", "OTHER", False, False),
    ("HOSTNAME", "context", "OTHER", False, False),
    ("PARTIAL_IDENTIFIER", "context", "OTHER", False, False),
]
# The 16 classes that v2 adds: name -> (v1 parent, tier, legacy label, masked by default, annotated).
V2_NEW = {
    "NATIONAL_ID": ("GOVERNMENT_ID", "direct", "ID_NUMBER", True, False),
    "TAX_ID": ("GOVERNMENT_ID", "direct", "ID_NUMBER", True, False),
    "SOCIAL_SECURITY_NUMBER": ("GOVERNMENT_ID", "direct", "ID_NUMBER", True, False),
    "BIOMETRIC_ID": ("CUSTOMER_ID", "direct", "ID_NUMBER", True, False),
    "TRAVEL_BOOKING_REFERENCE": ("REFERENCE_NUMBER", "direct", "OTHER", True, False),
    "PLACE_OF_BIRTH": ("LOCATION", "direct", "LOCATION", True, True),
    "HEALTH_CONDITION": ("HEALTH", "sensitive", "OTHER", False, True),
    "MEDICATION": ("HEALTH", "sensitive", "OTHER", False, True),
    "MEDICAL_PROCEDURE": ("HEALTH", "sensitive", "OTHER", False, True),
    "MEDICAL_TEST_RESULT": ("HEALTH", "sensitive", "OTHER", False, True),
    "GENETIC_DATA": ("HEALTH", "sensitive", "OTHER", False, True),
    "MENTAL_HEALTH": ("HEALTH", "sensitive", "OTHER", False, True),
    "SUBSTANCE_USE": ("HEALTH", "sensitive", "OTHER", False, True),
    "MEDICAL_CODE": ("HEALTH", "sensitive", "OTHER", False, False),
    "REGION_OR_COUNTRY": ("LOCATION", "context", "LOCATION", False, True),
    "TIMESTAMP": ("DATE", "context", "DATE", False, True),
}
HEALTH_CLASSES = {name for name, row in V2_NEW.items() if row[0] == "HEALTH"}


def rows(space: str) -> list[tuple]:
    return [tuple(wide) for wide in policy.classes(space).values()]


def v1_doc(spans, **meta) -> Doc:
    meta = {"label_space": "v1", "span_types": [""] * len(spans), "annotated_classes": sorted(policy.annotated_classes(V1)), **meta}
    return Doc(id="d", source="unit", lang="en", text=TEXT, spans=spans, meta=meta)


def v2_doc(spans, **meta) -> Doc:
    """A new v2 document: every span comes from the sheet, with an entity type."""
    meta = {"label_space": "v2", "span_types": ["some_type"] * len(spans), "span_sources": ["sheet"] * len(spans),
            "annotated_classes": sorted(policy.annotated_classes(V2)), **meta}
    return Doc(id="d", source="unit", lang="en", text=TEXT, spans=spans, meta=meta)


def test_the_label_spaces_and_their_scored_policies():
    assert policy.LABEL_SPACES == (V0, V1, V2) == (policy.V0, policy.V1, policy.V2)
    assert policy.SCORED_POLICIES == {"v0": ("legacy",), "v1": ("default", "all"), "v2": ("default", "all")}
    with pytest.raises(ValueError, match="no class table"):
        policy.classes(V0)  # v0 has labels, not classes
    with pytest.raises(ValueError, match="no class table"):
        policy.classes("v9")


def test_the_v1_table_is_frozen():
    assert rows(V1) == V1_ROWS and len(policy.classes(V1)) == 56
    v1 = policy.policies(V1)
    assert list(v1) == ["legacy", "default", "all"] and (len(v1["legacy"]), len(v1["default"]), len(v1["all"])) == (27, 31, 56)
    assert v1["legacy"] == sorted(name for name, _, legacy, _, _ in V1_ROWS if legacy in MUST_MASK)
    assert v1["default"] == sorted(name for name, tier, _, _, _ in V1_ROWS if tier == "direct" and name != "BANK_ROUTING_CODE")
    assert set(v1["legacy"]) - set(v1["default"]) == {"BANK_ROUTING_CODE"}
    assert set(v1["default"]) - set(v1["legacy"]) == {"PROPERTY_ID", "CARD_EXPIRY", "PROFILE_URL", "ONLINE_ID", "GEO_COORDINATES"}
    assert len(policy.annotated_classes(V1)) == 18 and "HEALTH" in policy.annotated_classes(V1)
    assert policy.trained_labels(V1) == sorted(policy.classes(V1))


def test_the_v2_table_has_70_classes():
    v2 = policy.classes(V2)
    assert len(v2) == 70 and len(policy.trained_labels(V2)) == 70 and policy.trained_labels(V2) == sorted(v2)
    assert set(v2) == {name for name, *_ in V1_ROWS} - {"GOVERNMENT_ID", "HEALTH"} | set(V2_NEW)
    assert policy.V1_PARENT == {name: row[0] for name, row in V2_NEW.items()}
    assert {name: tuple(v2[name])[1:] for name in V2_NEW} == {name: row[1:] for name, row in V2_NEW.items()}
    # the 54 classes that stay keep their row; the default mask is the one change (decision A1 of 2026-11-26)
    stay = [row for row in V1_ROWS if row[0] not in ("GOVERNMENT_ID", "HEALTH")]
    assert [tuple(v2[row[0]])[:3] + tuple(v2[row[0]])[4:] for row in stay] == [row[:3] + row[4:] for row in stay] and len(stay) == 54
    assert {row[0] for row in stay if v2[row[0]].masked != row[3]} == {"BANK_ROUTING_CODE", "COMPANY_ID"}
    assert len(policy.annotated_classes(V2)) == 27
    assert policy.annotated_classes(V2) == policy.annotated_classes(V1) - {"HEALTH"} | {name for name, row in V2_NEW.items() if row[4]}
    assert "MEDICAL_CODE" not in policy.annotated_classes(V2) and "PLACE_OF_BIRTH" in policy.annotated_classes(V2)  # the two named exceptions


def test_the_v2_default_policy_is_every_direct_class_plus_company_id():
    v2, default = policy.classes(V2), policy.policies(V2)["default"]
    assert default == sorted(name for name, wide in v2.items() if wide.tier == "direct" or name == "COMPANY_ID") and len(default) == 38
    assert default == sorted(name for name, wide in v2.items() if wide.masked)
    assert {"BANK_ROUTING_CODE", "COMPANY_ID", "PLACE_OF_BIRTH", "TRAVEL_BOOKING_REFERENCE"} <= set(default)
    assert "ORGANIZATION" not in default and not set(default) & HEALTH_CLASSES
    assert "COMPANY_ID" not in policy.policies(V1)["default"] and "BANK_ROUTING_CODE" not in policy.policies(V1)["default"]  # v1 is frozen


def test_a_new_class_keeps_the_legacy_label_of_its_v1_parent():
    for name in policy.classes(V2):
        assert policy.to_legacy(name, V2) == policy.to_legacy(policy.V1_PARENT.get(name, name), V1), name
    legacy = policy.policies(V2)["legacy"]
    assert legacy == sorted(policy.from_v1(policy.policies(V1)["legacy"])) and len(legacy) == 30
    assert legacy == sorted(name for name, wide in policy.classes(V2).items() if wide.legacy_label in MUST_MASK)
    assert set(legacy) - set(policy.policies(V1)["legacy"]) == {"NATIONAL_ID", "TAX_ID", "SOCIAL_SECURITY_NUMBER", "BIOMETRIC_ID"}
    assert set(policy.policies(V2)["default"]) - set(legacy) == {
        "PROPERTY_ID", "CARD_EXPIRY", "PROFILE_URL", "ONLINE_ID", "GEO_COORDINATES", "PLACE_OF_BIRTH", "TRAVEL_BOOKING_REFERENCE", "COMPANY_ID"}
    assert set(legacy) <= set(policy.policies(V2)["default"])  # v2 masks BANK_ROUTING_CODE by default
    # the one named exception of decision L5 is a move of an entity type, not a split of a class: a civil registry
    # record number was a CASE_NUMBER in v1 (not masked by "legacy") and is a NATIONAL_ID in v2 (masked)
    assert policy.to_legacy("CASE_NUMBER", V1) == policy.to_legacy("CASE_NUMBER", V2) == "OTHER" and policy.to_legacy("NATIONAL_ID", V2) == "ID_NUMBER"


def test_to_legacy_takes_the_label_space():
    assert {policy.to_legacy(name, V1) for name in policy.classes(V1)} == LABELS  # every v0 label has a class
    assert {policy.to_legacy(name, V2) for name in policy.classes(V2)} == LABELS
    assert policy.to_legacy("POSTAL_CODE", V1) == "ADDRESS" and policy.to_legacy("CARD_EXPIRY", V2) == "DATE"
    assert policy.to_legacy("HEALTH", V1) == "OTHER" and policy.to_legacy("GOVERNMENT_ID", V1) == "ID_NUMBER"
    for name, space in (("PERSON", V1), ("NAME", V2), ("", V1), ("GOVERNMENT_ID", V2), ("HEALTH", V2), ("NATIONAL_ID", V1)):
        with pytest.raises(ValueError, match="unknown class"):
            policy.to_legacy(name, space)
    with pytest.raises(TypeError):
        policy.to_legacy("EMAIL")  # no default for the space


def test_from_v1_turns_v1_class_names_into_v2_classes():
    assert policy.from_v1(["EMAIL"]) == ["EMAIL"]
    assert policy.from_v1(["GOVERNMENT_ID", "CUSTOMER_ID"]) == ["NATIONAL_ID", "TAX_ID", "SOCIAL_SECURITY_NUMBER", "CUSTOMER_ID", "BIOMETRIC_ID"]
    assert set(policy.from_v1(["HEALTH"])) == HEALTH_CLASSES and len(HEALTH_CLASSES) == 8
    assert policy.from_v1(["LOCATION", "DATE", "REFERENCE_NUMBER"]) == [
        "LOCATION", "PLACE_OF_BIRTH", "REGION_OR_COUNTRY", "DATE", "TIMESTAMP", "REFERENCE_NUMBER", "TRAVEL_BOOKING_REFERENCE"]
    assert sorted(policy.from_v1(policy.classes(V1))) == sorted(policy.classes(V2))  # every v2 class comes from one v1 class
    with pytest.raises(ValueError, match="unknown v1 class 'NATIONAL_ID'"):
        policy.from_v1(["NATIONAL_ID"])


def test_a_name_of_two_label_spaces_means_the_same_in_both():
    for space in (V1, V2):
        shared = set(policy.classes(space)) & LABELS
        assert shared == {"AGE", "DATE", "DATE_OF_BIRTH", "EMAIL", "IP_ADDRESS", "LOCATION", "PHONE", "URL", "USERNAME"}
        default = policy.policies(space)["default"]
        assert all(policy.to_legacy(name, space) == name and (name in MUST_MASK) == (name in default) for name in shared)


def test_the_policies_of_each_label_space():
    assert policy.policies(V0) == {name: sorted(MUST_MASK) for name in policy.POLICY_NAMES}
    assert policy.trained_labels(V0) == sorted(MUST_MASK)
    v2 = policy.policies(V2)
    assert list(v2) == ["legacy", "default", "all", *policy.PRESETS] and len(v2) == 13
    assert v2["all"] == sorted(policy.classes(V2)) and all(v2[name] == sorted(set(v2[name])) for name in v2)
    v2["default"].append("X")
    assert "X" not in policy.policies(V2)["default"]  # a caller gets its own lists


def test_the_presets():
    default = set(policy.policies(V2)["default"])
    assert {name: set(members) for name, members in policy.PRESETS.items()} == {
        "secrets": {"PASSWORD", "PIN_OR_CODE", "API_KEY_TOKEN", "PRIVATE_KEY", "CARD_SECURITY_CODE"},
        "gdpr_art9": {"ETHNICITY", "POLITICAL_OR_UNION", "RELIGION", "SEXUAL_ORIENTATION", "BIOMETRIC_ID", "PHYSICAL_DESCRIPTION"} | HEALTH_CLASSES,
        "gdpr_art10": {"CRIMINAL_RECORD"},
        "hipaa_safe_harbor": default | {"LOCATION", "DATE", "TIMESTAMP", "AGE", "URL", "CASE_NUMBER", "REFERENCE_NUMBER", "PARTIAL_IDENTIFIER", "ORGANIZATION"},
        "pci_cardholder": {"PAYMENT_CARD", "PERSON_NAME", "CARD_EXPIRY"},
        "pci_sad": {"CARD_SECURITY_CODE", "PIN_OR_CODE", "PAYMENT_CARD"},
        "ccpa_sensitive": {"SOCIAL_SECURITY_NUMBER", "NATIONAL_ID", "TAX_ID", "DRIVING_LICENCE_NUMBER", "PASSPORT_NUMBER", "PARTIAL_IDENTIFIER", "USERNAME",
                           "BANK_ACCOUNT", "PAYMENT_CARD", "CARD_SECURITY_CODE", "PIN_OR_CODE", "PASSWORD", "API_KEY_TOKEN", "PRIVATE_KEY", "GEO_COORDINATES",
                           "ETHNICITY", "NATIONALITY", "RELIGION", "POLITICAL_OR_UNION", "BIOMETRIC_ID", "SEXUAL_ORIENTATION"} | HEALTH_CLASSES,
        "mental_health_topic": {"MENTAL_HEALTH", "MEDICATION", "MEDICAL_CODE", "MEDICAL_TEST_RESULT"},
        "substance_use_topic": {"SUBSTANCE_USE", "MEDICATION", "MEDICAL_CODE"},
        "sensitive_services": {"MENTAL_HEALTH", "SUBSTANCE_USE", "HEALTH_CONDITION", "MEDICATION", "MEDICAL_CODE", "MEDICAL_PROCEDURE"},
    }
    assert len(policy.PRESETS) == 10 and len(policy.PRESETS["hipaa_safe_harbor"]) == 47 and "REGION_OR_COUNTRY" not in policy.PRESETS["hipaa_safe_harbor"]
    for name, members in policy.PRESETS.items():
        assert set(members) <= set(policy.classes(V2)) and members == sorted(set(members)), name  # no v1 name, no "default" entry
    assert "PHYSICAL_DESCRIPTION" in policy.PRESETS["gdpr_art9"] and len(policy.PRESETS["gdpr_art9"]) == 14
    assert not set(policy.PRESETS) & set(policy.POLICY_NAMES) and not set(policy.PRESETS) & set(policy.policies(V1))


def test_check_doc_accepts_a_v0_document_with_the_16_legacy_labels():
    assert len(MUST_MASK) == 10 and len(OPTIONAL) == 6
    for label in LABELS:
        check_doc(Doc(id="d", source="unit", lang="en", text=TEXT, spans=[Span(5, 13, label)]))
    with pytest.raises(ValueError, match="unknown label 'PERSON_NAME'"):
        check_doc(Doc(id="d", source="unit", lang="en", text=TEXT, spans=[Span(5, 13, "PERSON_NAME")]))


def test_check_doc_accepts_a_v1_document_with_class_names():
    for name in policy.classes(V1):
        check_doc(v1_doc([Span(5, 13, name)]))
    check_doc(v1_doc([Span(5, 13, "PERSON_NAME"), Span(17, 21, "ORGANIZATION")], span_types=["person_full_name", ""], annotated_classes=["ORGANIZATION"]))
    check_doc(v1_doc([], annotated_classes=[]))


@pytest.mark.parametrize(("spans", "meta", "message"), [
    ([Span(5, 13, "PERSON")], {}, "unknown label 'PERSON'"),  # a v0 label in a v1 document
    ([Span(5, 13, "NATIONAL_ID")], {}, "unknown label 'NATIONAL_ID'"),  # a v2 class in a v1 document
    ([Span(5, 13, "PERSON_NAME")], {"span_types": []}, "span_types"),
    ([Span(5, 13, "PERSON_NAME")], {"span_types": None}, "span_types"),
    ([Span(5, 13, "PERSON_NAME")], {"annotated_classes": None}, "annotated_classes"),
    ([Span(5, 13, "PERSON_NAME")], {"annotated_classes": "HEALTH"}, "annotated_classes"),
    ([Span(5, 13, "PERSON_NAME")], {"annotated_classes": ["EMAIL"]}, "annotated_classes"),  # EMAIL is not an annotated class
    ([Span(5, 13, "PERSON_NAME")], {"annotated_classes": ["TIMESTAMP"]}, "annotated_classes"),  # a v2 class
    ([Span(4, 13, "PERSON_NAME")], {}, "white space"),
    ([Span(5, 13, "PERSON_NAME")], {"label_space": "v9"}, "unknown label space"),
])
def test_check_doc_rejects_a_bad_v1_document(spans, meta, message):
    with pytest.raises(ValueError, match=message):
        check_doc(v1_doc(spans, **meta))


NAME, COMPANY, PHONE, NOW = Span(5, 13, "PERSON_NAME"), Span(17, 21, "ORGANIZATION"), Span(25, 33, "PHONE"), Span(34, 37, "MEDICAL_CODE")
RELABEL = {"from": "v1", "steps": [1, 2], "residual": 0}


def test_check_doc_accepts_a_v2_document():
    for name in policy.classes(V2):
        check_doc(v2_doc([Span(5, 13, name)]))
    check_doc(v2_doc([], annotated_classes=[]))
    # a new document: the annotator pass adds annotated classes, each span has a type, look-alikes stand outside the spans
    check_doc(v2_doc([NAME, COMPANY, PHONE], span_types=["person_full_name", "organization_name", "phone_number"],
                     span_sources=["sheet", "annotator", "sheet"], no_label=[[0, 4, "order_number"], [34, 37, "ticket_id"]]))
    # an old document after the remap: step 1 alone may leave a span without a type, and a closed class may come from the annotator
    check_doc(v2_doc([NAME, NOW], span_types=["person_full_name", ""], span_sources=["sheet", "annotator"], relabel={"from": "v1", "steps": [1], "residual": 1}))
    check_doc(v2_doc([NAME, NOW], span_types=["person_full_name", "diagnosis_code"], span_sources=["sheet", "annotator"], relabel=RELABEL))
    for steps in ([1], [1, 2], [1, 2, 3], [1, 2, 3, 4], [1, 3]):
        check_doc(v2_doc([NAME], relabel={"from": "v1", "steps": steps, "residual": 0}))
    # the types and the sources follow the sorted spans, whatever the order of the span list
    check_doc(v2_doc([NOW, NAME], span_types=["person_full_name", "diagnosis_code"], span_sources=["sheet", "annotator"], relabel=RELABEL))


@pytest.mark.parametrize(("spans", "meta", "message"), [
    ([Span(5, 13, "PERSON")], {}, "unknown label 'PERSON'"),  # a v0 label
    ([Span(5, 13, "HEALTH")], {}, "unknown label 'HEALTH'"),  # a class that v2 split
    ([Span(5, 13, "GOVERNMENT_ID")], {}, "unknown label 'GOVERNMENT_ID'"),
    ([Span(4, 13, "PERSON_NAME")], {}, "white space"),
    ([NAME], {"span_types": []}, "span_types"),
    ([NAME], {"span_types": None}, "span_types"),
    ([NAME], {"span_types": [7]}, "span_types"),
    ([NAME], {"span_types": [""]}, "without an entity type"),  # a new document has a type on every span
    ([NAME], {"span_types": [""], "relabel": RELABEL}, "without an entity type"),  # so has an old document after step 2
    ([NAME], {"span_sources": None}, "span_sources"),
    ([NAME], {"span_sources": []}, "span_sources"),
    ([NAME], {"span_sources": ["writer"]}, "span_sources"),
    ([NAME], {"span_sources": ["annotator"]}, "closed class PERSON_NAME"),  # only an old document has such a span
    ([NAME, NOW], {"span_sources": ["sheet", "annotator"]}, "closed class MEDICAL_CODE"),
    ([NAME], {"annotated_classes": None}, "annotated_classes"),
    ([NAME], {"annotated_classes": "TIMESTAMP"}, "annotated_classes"),
    ([NAME], {"annotated_classes": ["HEALTH"]}, "annotated_classes"),  # a v1 class
    ([NAME], {"annotated_classes": ["MEDICAL_CODE"]}, "annotated_classes"),  # a closed class
    ([NAME], {"relabel": [1]}, "relabel"),
    ([NAME], {"relabel": {"from": "v0", "steps": [1], "residual": 0}}, "relabel"),
    ([NAME], {"relabel": {"from": "v1", "residual": 0}}, "relabel"),
    ([NAME], {"relabel": {"from": "v1", "steps": [], "residual": 0}}, "relabel"),
    ([NAME], {"relabel": {"from": "v1", "steps": [2], "residual": 0}}, "relabel"),
    ([NAME], {"relabel": {"from": "v1", "steps": [1, 1], "residual": 0}}, "relabel"),
    ([NAME], {"relabel": {"from": "v1", "steps": [1, 3, 2], "residual": 0}}, "relabel"),
    ([NAME], {"relabel": {"from": "v1", "steps": [1, 5], "residual": 0}}, "relabel"),
    ([NAME], {"relabel": {"from": "v1", "steps": [1, 2]}}, "relabel"),
    ([NAME], {"relabel": {"from": "v1", "steps": [1, 2], "residual": -1}}, "relabel"),
    ([NAME], {"no_label": [[0, 4]]}, "no_label"),
    ([NAME], {"no_label": [[4, 0, "order_number"]]}, "no_label"),
    ([NAME], {"no_label": [[30, 99, "order_number"]]}, "no_label"),
    ([NAME], {"no_label": "0-4"}, "no_label"),
    ([NAME, PHONE], {"no_label": [[0, 4, "order_number"], [12, 16, "order_number"]]}, "overlaps the no_label entry"),
    ([NAME], {"label_space": "v9"}, "unknown label space"),
])
def test_check_doc_rejects_a_bad_v2_document(spans, meta, message):
    with pytest.raises(ValueError, match=message):
        check_doc(v2_doc(spans, **meta))


def test_legacy_doc_maps_the_classes_and_drops_the_class_meta():
    spans = [Span(5, 13, "PERSON_NAME"), Span(17, 21, "ORGANIZATION"), Span(25, 33, "PHONE")]
    v1, v2 = v1_doc(spans, country="US"), v2_doc(spans, country="US", relabel=RELABEL, no_label=[[0, 4, "order_number"]])
    for doc, space in ((v1, V1), (v2, V2)):
        legacy = policy.legacy_doc(doc, space)
        assert legacy.spans == [Span(5, 13, "PERSON"), Span(17, 21, "ORG"), Span(25, 33, "PHONE")] and legacy.meta == {"country": "US"}
        assert policy.label_space(legacy) == "v0" and policy.label_space(doc) == space
        check_doc(legacy)
        assert doc.spans[0].label == "PERSON_NAME"  # the document is not changed
    split = v2_doc([Span(5, 13, "NATIONAL_ID"), Span(17, 21, "MENTAL_HEALTH"), Span(25, 33, "PLACE_OF_BIRTH"), Span(34, 37, "TIMESTAMP")])
    assert [span.label for span in policy.legacy_doc(split, V2).spans] == ["ID_NUMBER", "OTHER", "LOCATION", "DATE"]
    v0 = Doc(id="d", source="unit", lang="en", text=TEXT, spans=[Span(5, 13, "PERSON")])
    assert policy.legacy_doc(v0, V0) is v0
    for doc, space in ((v1, V2), (v2, V1), (v0, V1), (v2, V0)):
        with pytest.raises(ValueError, match="is a document of the label space"):
            policy.legacy_doc(doc, space)


def test_masked_spans_per_label_space():
    predicted = [Span(0, 4, "PERSON"), Span(5, 13, "PERSON_NAME"), Span(17, 21, "ORG"), Span(22, 24, "PROPERTY_ID"), Span(25, 33, "BANK_ROUTING_CODE"),
                 Span(34, 35, "COMPANY_ID"), Span(35, 36, "PLACE_OF_BIRTH"), Span(36, 37, "ORGANIZATION")]
    assert policy.masked_spans(predicted) == [Span(0, 4, "PERSON")] == policy.masked_spans(predicted, V0)
    assert policy.masked_spans(predicted, V1) == [Span(0, 4, "PERSON"), Span(5, 13, "PERSON_NAME"), Span(22, 24, "PROPERTY_ID")]
    assert policy.masked_spans(predicted, V2) == [span for span in predicted if span.label not in ("ORG", "ORGANIZATION")]


def test_a_mask_policy_fits_the_gold_labels_of_one_label_space():
    policy.check_policy("legacy", V0)
    for space in (V1, V2):
        policy.check_policy("default", space)
        policy.check_policy("all", space)
        with pytest.raises(ValueError, match=f"'legacy' does not fit a data set of the label space {space}: use 'default' or 'all'"):
            policy.check_policy("legacy", space)  # classes of the default policy would count as misses
    for name in ("default", "all"):
        with pytest.raises(ValueError, match=f"'{name}' does not fit a data set of the label space v0: use 'legacy'"):
            policy.check_policy(name, V0)
    for name in policy.PRESETS:  # a preset is a mask list of the product, not a scored policy
        with pytest.raises(ValueError, match=f"'{name}' does not fit a data set of the label space v2: use 'default' or 'all'"):
            policy.check_policy(name, V2)
