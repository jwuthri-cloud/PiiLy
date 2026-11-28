import hashlib
import json
import shutil

from pathlib import Path

import pytest
from test_token_classifier import TableSession, model_folder

from piily import eval as ev
from piily import policy
from piily.detectors import piily_local
from piily.types import Doc, Span, write_jsonl

TEXT = "o top_o o parcel o routing o health o mail ana@example.org"
#       0123456789012345678901234567890123456789012345678901234567
# the table model masks: top_o (PERSON_NAME) and parcel (PROPERTY_ID) by default, top_o and routing (FINANCIAL) with
# "legacy", and also health with "all"
OLD_DOC = Doc(id="old-1", source="unit", lang="en", text=TEXT, spans=[Span(2, 7, "PERSON"), Span(19, 26, "FINANCIAL"), Span(43, 58, "EMAIL")])
WIDE_DOC = Doc(id="wide-1", source="unit", lang="en", text=TEXT,
               spans=[Span(2, 7, "PERSON_NAME"), Span(10, 16, "PROPERTY_ID"), Span(29, 35, "HEALTH")],
               meta={"label_space": "v1", "span_types": ["", "", ""], "annotated_classes": sorted(policy.annotated_classes("v1"))})
V2_TEXT = "o top_o o parcel o routing o health o idsplit o company"
#          0123456789012345678901234567890123456789012345678901234
# the table model of the label space v2 masks by default: top_o (PERSON_NAME), parcel (PROPERTY_ID), routing (BANK_ROUTING_CODE),
# idsplit (NATIONAL_ID) and company (COMPANY_ID); with "all" also health (MENTAL_HEALTH)
V2_DOC = Doc(id="v2-1", source="unit", lang="en", text=V2_TEXT,
             spans=[Span(2, 7, "PERSON_NAME"), Span(10, 16, "PROPERTY_ID"), Span(29, 35, "MENTAL_HEALTH"), Span(38, 45, "TAX_ID"), Span(48, 55, "COMPANY_ID")],
             meta={"label_space": "v2", "span_types": ["person_full_name", "land_parcel_id", "mental_health_condition", "de_steuer_id", "company_register_number"],
                   "span_sources": ["sheet", "sheet", "annotator", "sheet", "sheet"], "annotated_classes": sorted(policy.annotated_classes("v2"))})


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """Temporary data, prediction and score folders with a v0 set "old", a v1 set "wide" and a v2 set "wide2"; model.onnx is not run (TableSession)."""
    monkeypatch.setattr(ev, "DATA", tmp_path / "data")
    monkeypatch.setattr(ev, "PREDICTIONS", tmp_path / "predictions")
    monkeypatch.setattr(ev, "SCORES", tmp_path / "eval" / "scores.json")
    monkeypatch.setattr(piily_local.ort, "InferenceSession", lambda path, *args, **kwargs: TableSession(piily_local.read_config(Path(path).parent)["piily_label_space"]))
    monkeypatch.delenv("PIILY_POLICY", raising=False)
    write_jsonl(ev.DATA / "old.jsonl", [OLD_DOC])
    write_jsonl(ev.DATA / "wide.jsonl", [WIDE_DOC])
    write_jsonl(ev.DATA / "wide2.jsonl", [V2_DOC])
    return tmp_path


def use_model(monkeypatch, folder, weights: bytes = b"weights", policy: str | None = None, space: str = "v1"):
    """Make a model folder of this label space (its name is the model name) and point the piily_local detector at it."""
    model_folder(folder, space=space)
    (folder / "model.onnx").write_bytes(weights)
    monkeypatch.setenv("PIILY_MODEL_DIR", str(folder))
    if policy is not None:
        monkeypatch.setenv("PIILY_POLICY", policy)


def rows(path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def labels(path) -> list[str]:
    return [span["label"] for row in rows(path) for span in row["spans"]]


def test_piily_local_writes_one_prediction_file_per_model_and_policy(workspace, monkeypatch, capsys):
    folder = ev.PREDICTIONS / "piily_local"
    use_model(monkeypatch, workspace / "models" / "pilot_a", b"a", policy="default")
    ev.predict("piily_local", "wide", threads=1, chunk=32)
    default_file = folder / "pilot_a" / "default" / "wide.jsonl"
    assert rows(default_file) == [{"id": "wide-1", "model": "pilot_a", "policy": "default",
                                   "spans": [{"start": 2, "end": 7, "label": "PERSON_NAME"}, {"start": 10, "end": 16, "label": "PROPERTY_ID"}]}]
    timing = json.loads(default_file.with_suffix(".timing.json").read_text())
    assert timing["detector"] == "piily_local/pilot_a/default" and timing["dataset"] == "wide" and timing["docs"] == 1
    assert (timing["model"], timing["policy"], timing["threshold"], timing["model_label_space"]) == ("pilot_a", "default", 0.5, "v1")
    assert timing["model_sha256"] == hashlib.sha256(b"a").hexdigest() and timing["model_dir"] == str(workspace / "models" / "pilot_a")
    before = default_file.read_bytes()

    monkeypatch.setenv("PIILY_POLICY", "all")  # another policy of the same model
    ev.predict("piily_local", "wide", threads=1, chunk=32)
    assert labels(folder / "pilot_a" / "all" / "wide.jsonl") == ["PERSON_NAME", "PROPERTY_ID", "BANK_ROUTING_CODE", "HEALTH"]
    use_model(monkeypatch, workspace / "models" / "pilot_b", b"b", policy="default")  # another model
    ev.predict("piily_local", "wide", threads=1, chunk=32)
    assert rows(folder / "pilot_b" / "default" / "wide.jsonl")[0]["model"] == "pilot_b"
    assert default_file.read_bytes() == before  # nothing wrote over the first file

    capsys.readouterr()
    ev.score()
    scores = json.loads(ev.SCORES.read_text())
    assert [(row["detector"], row["dataset"], row["model"], row["policy"]) for row in scores] == [
        ("piily_local/pilot_a/all", "wide", "pilot_a", "all"), ("piily_local/pilot_a/default", "wide", "pilot_a", "default"),
        ("piily_local/pilot_b/default", "wide", "pilot_b", "default")]
    assert all(row["label_space"] == "v1" and row["by_lang"]["all"]["miss_rate"] == 0.0 for row in scores)
    assert scores[0]["by_class"]["HEALTH"]["span_recall_full"] == 1.0 and scores[1]["by_class"]["HEALTH"]["span_recall_full"] == 0.0
    table = capsys.readouterr().out.splitlines()
    assert [line.split()[2] for line in table[1:5]] == ["piily_local/pilot_a/default"] * 2 + ["piily_local/pilot_b/default"] * 2  # "all" and "en"
    assert table[5].startswith("wide piily_local/pilot_a/all: recall per class and per tier only")  # the report rule


def test_a_mask_policy_that_does_not_fit_the_label_space_of_the_data_set_is_an_error(workspace, monkeypatch):
    use_model(monkeypatch, workspace / "models" / "pilot")
    message = "'wide': the mask policy 'legacy' does not fit a data set of the label space v1: use 'default' or 'all'.*PIILY_POLICY"
    with pytest.raises(ValueError, match=message):
        ev.predict("piily_local", "wide", threads=1, chunk=32)  # no PIILY_POLICY: "legacy"
    for policy in ("default", "all"):
        monkeypatch.setenv("PIILY_POLICY", policy)
        with pytest.raises(ValueError, match=f"'old': the mask policy '{policy}' does not fit a data set of the label space v0: use 'legacy'"):
            ev.predict("piily_local", "old", threads=1, chunk=32)
    assert not ev.PREDICTIONS.exists()  # a refused run writes nothing

    monkeypatch.delenv("PIILY_POLICY")
    ev.predict("piily_local", "old", threads=1, chunk=32)
    legacy_file = ev.PREDICTIONS / "piily_local" / "pilot" / "legacy" / "old.jsonl"
    assert labels(legacy_file) == ["PERSON", "FINANCIAL"]
    ev.score()
    assert [(row["detector"], row["policy"]) for row in json.loads(ev.SCORES.read_text())] == [("piily_local/pilot/legacy", "legacy")]

    legacy_file.with_name("wide.jsonl").write_text(json.dumps({"id": "wide-1", "spans": [], "model": "pilot", "policy": "legacy"}) + "\n")
    with pytest.raises(ValueError, match="'wide': the mask policy 'legacy' does not fit"):
        ev.score()


def test_score_refuses_a_prediction_file_in_the_folder_of_another_model_or_policy(workspace, monkeypatch):
    use_model(monkeypatch, workspace / "models" / "pilot", policy="default")
    ev.predict("piily_local", "wide", threads=1, chunk=32)
    default_file = ev.PREDICTIONS / "piily_local" / "pilot" / "default" / "wide.jsonl"
    (default_file.parents[1] / "all").mkdir()
    shutil.move(default_file, default_file.parents[1] / "all" / "wide.jsonl")
    with pytest.raises(ValueError, match="does not name the model and the policy of its folder"):
        ev.score()


def test_two_models_with_the_same_folder_name_are_an_error(workspace, monkeypatch):
    use_model(monkeypatch, workspace / "run1" / "pilot", b"first", policy="default")
    ev.predict("piily_local", "wide", threads=1, chunk=32)
    first_file = ev.PREDICTIONS / "piily_local" / "pilot" / "default" / "wide.jsonl"
    before = first_file.read_bytes()
    for policy in ("default", "all"):
        use_model(monkeypatch, workspace / "run2" / "pilot", b"second", policy=policy)
        with pytest.raises(ValueError, match="another model with the folder name 'pilot'.*give the folder .*run2/pilot another name"):
            ev.predict("piily_local", "wide", threads=1, chunk=32)
    assert first_file.read_bytes() == before and not (first_file.parents[1] / "all").exists()
    use_model(monkeypatch, workspace / "copy" / "pilot", b"first", policy="all")  # the same weights in another place
    ev.predict("piily_local", "wide", threads=1, chunk=32)
    assert (first_file.parents[1] / "all" / "wide.jsonl").exists()


def test_the_model_name_is_the_name_of_the_given_folder_also_for_a_symbolic_link(workspace, monkeypatch):
    use_model(monkeypatch, workspace / "runs" / "pilot" / "run", policy="default")
    (workspace / "models").mkdir()
    (workspace / "models" / "pilot_c").symlink_to(workspace / "runs" / "pilot" / "run")
    monkeypatch.setenv("PIILY_MODEL_DIR", f"{workspace}/models/../models/pilot_c/")
    ev.predict("piily_local", "wide", threads=1, chunk=32)
    assert rows(ev.PREDICTIONS / "piily_local" / "pilot_c" / "default" / "wide.jsonl")[0]["model"] == "pilot_c"


def test_a_v2_model_predicts_and_scores_a_v2_set(workspace, monkeypatch):
    use_model(monkeypatch, workspace / "models" / "pilot2", policy="default", space="v2")
    ev.predict("piily_local", "wide2", threads=1, chunk=32)
    default_file = ev.PREDICTIONS / "piily_local" / "pilot2" / "default" / "wide2.jsonl"
    assert labels(default_file) == ["PERSON_NAME", "PROPERTY_ID", "BANK_ROUTING_CODE", "NATIONAL_ID", "COMPANY_ID"]
    assert json.loads(default_file.with_suffix(".timing.json").read_text())["model_label_space"] == "v2"
    monkeypatch.setenv("PIILY_POLICY", "all")
    ev.predict("piily_local", "wide2", threads=1, chunk=32)
    monkeypatch.delenv("PIILY_POLICY")  # "legacy" of a v2 model on a v0 set: v0 labels, as with a v1 model
    ev.predict("piily_local", "old", threads=1, chunk=32)
    assert labels(ev.PREDICTIONS / "piily_local" / "pilot2" / "legacy" / "old.jsonl") == ["PERSON", "FINANCIAL"]
    ev.score()
    by_all, by_default, legacy = json.loads(ev.SCORES.read_text())
    assert [row["detector"] for row in (by_all, by_default, legacy)] == [f"piily_local/pilot2/{name}" for name in ("all", "default", "legacy")]
    assert by_default["label_space"] == "v2" and by_default["by_lang"]["all"]["miss_rate"] == 0.0  # the tax id is masked, with another class name
    assert by_default["by_lang"]["all"]["overmasked_chars"] == 7  # "routing" is ordinary text in this document
    assert by_default["by_class"]["MENTAL_HEALTH"]["span_recall_full"] == 0.0 and by_all["by_class"]["MENTAL_HEALTH"]["span_recall_full"] == 1.0
    assert set(by_default["by_tier"]) == {"direct", "sensitive", "context"} and by_default["by_tier"]["context"]["gold_spans"] == 1  # COMPANY_ID
    assert "label_space" not in legacy and set(legacy["by_label"]) == {"PERSON", "FINANCIAL", "EMAIL"}


def test_default_and_all_need_a_model_of_the_label_space_of_the_data_set(workspace, monkeypatch):
    for model_space, dataset, data_space in (("v1", "wide2", "v2"), ("v2", "wide", "v1")):
        for name in ("default", "all"):
            use_model(monkeypatch, workspace / "models" / f"pilot_{model_space}", policy=name, space=model_space)
            message = f"'{dataset}': the mask policy '{name}' of a model of the label space {model_space} gives the labels of {model_space}, not of {data_space}"
            with pytest.raises(ValueError, match=message):
                ev.predict("piily_local", dataset, threads=1, chunk=32)
    use_model(monkeypatch, workspace / "models" / "pilot_v2", policy="gdpr_art9", space="v2")
    with pytest.raises(ValueError, match="'wide2': the mask policy 'gdpr_art9' does not fit a data set of the label space v2: use 'default' or 'all'"):
        ev.predict("piily_local", "wide2", threads=1, chunk=32)  # a preset is not a scored policy
    monkeypatch.delenv("PIILY_POLICY")
    with pytest.raises(ValueError, match="'wide2': the mask policy 'legacy' does not fit a data set of the label space v2"):
        ev.predict("piily_local", "wide2", threads=1, chunk=32)
    assert not ev.PREDICTIONS.exists()  # a refused run writes nothing


def test_the_other_detectors_keep_their_paths_and_their_file_content(workspace):
    for dataset in ("old", "wide"):
        ev.predict("regex_rules", dataset, threads=1, chunk=32)
        assert rows(ev.PREDICTIONS / "regex_rules" / f"{dataset}.jsonl") == [{"id": f"{dataset}-1", "spans": [{"start": 43, "end": 58, "label": "EMAIL"}]}]
    timing = json.loads((ev.PREDICTIONS / "regex_rules" / "old.timing.json").read_text())
    assert set(timing) == {"detector", "dataset", "docs", "characters", "seconds", "characters_per_second", "threads"} and timing["detector"] == "regex_rules"
    ev.score()
    old, wide = json.loads(ev.SCORES.read_text())
    assert list(old) == ["detector", "dataset", "by_lang", "by_label"] and (old["detector"], old["dataset"]) == ("regex_rules", "old")
    assert list(wide) == ["detector", "dataset", "label_space", "by_lang", "by_class", "by_tier"] and wide["detector"] == "regex_rules"
