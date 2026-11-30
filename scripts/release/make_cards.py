"""Write the short model cards (README.md) of the two released models from the score files. No number is typed by hand.

    cd <repo> && .venv/bin/python -I -B scripts/release/make_cards.py [<model> ...]      (no name: every model of MODELS)

Sources, per model (MODELS, "tables"): <folder>/final_tables.json (overall and per-class scores of the files of the model) and
<folder>/final_tables.md (the two CPU speed runs); results/logs/per_class_t05/per_class_t0.5.json (bardsai on the same
3,048 test documents: share of the gold characters of a class inside any bardsai span).
"""
import json
import sys
from pathlib import Path

ONE70 = Path("results/logs/one70/distill")  # the two models with mmBERT-small
LARGE = Path("results/logs/large_1129/release")  # the model with mmBERT-base
BARDSAI = Path("results/logs/per_class_t05/per_class_t0.5.json")
OUT = Path("results/release")
ACCOUNT = "Jwuthrich"
THRESHOLD = "0.5"

WHAT = {
    "PERSON_NAME": "name of a person", "DATE_OF_BIRTH": "date of birth", "EMAIL": "e-mail address", "PHONE": "phone or fax number",
    "STREET_ADDRESS": "street address", "POSTAL_CODE": "postal code written alone", "HEALTH_ID": "health insurance or patient number",
    "PASSPORT_NUMBER": "passport number", "DRIVING_LICENCE_NUMBER": "driving licence number", "RESIDENCE_PERMIT": "visa or residence permit number",
    "PROFESSIONAL_LICENCE": "licence number of a doctor, lawyer, ...", "VEHICLE_ID": "number plate or VIN", "CUSTOMER_ID": "customer, member or policy number",
    "EMPLOYEE_STUDENT_ID": "employee or student number", "PROPERTY_ID": "meter, land parcel or supply point number", "BANK_ACCOUNT": "IBAN or bank account number",
    "BANK_ROUTING_CODE": "BIC, routing number or sort code", "PAYMENT_CARD": "payment card number", "CARD_SECURITY_CODE": "card security code (CVV)",
    "CARD_EXPIRY": "card expiry date", "CRYPTO_WALLET": "crypto wallet address", "USERNAME": "login or handle", "PROFILE_URL": "link to the profile of one person",
    "IP_ADDRESS": "IP address", "DEVICE_ID": "MAC address, IMEI or serial number", "ONLINE_ID": "cookie, advertising or app id", "GEO_COORDINATES": "latitude and longitude",
    "PASSWORD": "password or passphrase", "PIN_OR_CODE": "PIN, one-time code or door code", "API_KEY_TOKEN": "API key or access token",
    "PRIVATE_KEY": "private key or seed phrase", "AGE": "age of a person", "GENDER": "sex or gender", "NATIONALITY": "nationality or citizenship",
    "MARITAL_STATUS": "marital status", "OCCUPATION": "job or job title", "EDUCATION": "degree, school level or grade", "INCOME": "salary, pension or account balance",
    "PHYSICAL_DESCRIPTION": "height, weight, hair, scar, tattoo", "ETHNICITY": "ethnic origin", "RELIGION": "religion or belief",
    "POLITICAL_OR_UNION": "political opinion, party or union membership", "SEXUAL_ORIENTATION": "sexual orientation",
    "CRIMINAL_RECORD": "offence, charge, conviction or sentence", "ORGANIZATION": "name of a company or institution", "LOCATION": "town, district or named place",
    "DATE": "date that is not a date of birth", "AMOUNT": "amount of money", "URL": "web address", "COMPANY_ID": "company register or VAT number",
    "REFERENCE_NUMBER": "order, invoice or ticket number", "CASE_NUMBER": "court case, police report or claim number", "HOSTNAME": "internal computer or network name",
    "PARTIAL_IDENTIFIER": "partly hidden value (`**** 4417`)", "HEALTH_CONDITION": "diagnosis, symptom, allergy or disability", "MEDICATION": "drug that a person takes, with its dose",
    "MEDICAL_PROCEDURE": "surgery, examination or therapy", "MEDICAL_TEST_RESULT": "lab value, blood pressure, blood type", "MEDICAL_CODE": "diagnosis or drug code (ICD-10, ATC)",
    "BIOMETRIC_ID": "id of a fingerprint, face or iris record", "NATIONAL_ID": "national identity number", "TAX_ID": "personal tax number",
    "SOCIAL_SECURITY_NUMBER": "social security number", "GENETIC_DATA": "gene, variant or genetic test", "MENTAL_HEALTH": "psychiatric condition or therapy",
    "SUBSTANCE_USE": "use of tobacco, alcohol or drugs", "REGION_OR_COUNTRY": "country, state or region", "PLACE_OF_BIRTH": "place of birth",
    "TIMESTAMP": "date with clock time (log line)", "TRAVEL_BOOKING_REFERENCE": "flight, rail or hotel booking reference",
}

MODELS = {
    "piily": {"title": "PiiLy", "hf": "piily-medium", "key": "same size (22 layers)", "tables": ONE70, "base": "mmBERT-small", "size": "Small: mmBERT-small, 22 layers.",
              "other_line": "Need a smaller and faster model? See [PiiLy small](https://huggingface.co/{account}/piily-small): about 2 times faster, a bit less accurate.",
              "notes": []},
    "piily-small": {"title": "PiiLy small", "hf": "piily-small", "key": "smaller (11 layers)", "tables": ONE70, "base": "mmBERT-small", "size": "Small: mmBERT-small, 11 layers.",
                    "other_line": "Need the best accuracy? See [PiiLy](https://huggingface.co/{account}/piily-medium): about 2 times slower, more accurate.",
                    "notes": ["- The INT8 file is so small because it keeps only the word pieces seen in training (51% of the word table). "
                              "For text with other scripts (Cyrillic, Greek, Arabic, Chinese), use the FP32 or FP16 file."]},
    "piily-large": {"title": "PiiLy large", "hf": "piily-large", "key": "large (mmBERT-base, 22 layers)", "tables": LARGE, "base": "mmBERT-base",
                    "size": "The largest and most accurate PiiLy model: mmBERT-base, 22 layers.",
                    "other_line": "Need a smaller and faster model? See [PiiLy](https://huggingface.co/{account}/piily-medium) (about 2 times faster) and "
                                  "[PiiLy small](https://huggingface.co/{account}/piily-small) (about 3 to 4 times faster). Both are a bit less accurate.",
                    "notes": ["- The INT8 file finds less than the FP32 file: R {int8_recall:.1f} against {fp32_recall:.1f} in the table of the files. "
                              "For the best accuracy use `onnx/model.onnx`, or `onnx/model_fp16.onnx` on a GPU."]},
}
FILES = (("FP32", "onnx/model.onnx", "CPU, best accuracy"), ("FP16", "onnx/model_fp16.onnx", "GPU"), ("INT8", "onnx/model_int8.onnx", "CPU, smallest file"))

bardsai = json.loads(BARDSAI.read_text())["by_class"]


def one(cell: dict) -> float:
    assert cell["n"] == 1
    return cell["mean"]


def speed(speed_lines: list[str], row_name: str) -> str:
    """Median time of a real document on 4 threads: the mean of the two speed runs."""
    cells = [line.split("|") for line in speed_lines if line.startswith(f"| {row_name} |") and line.split("|")[3].strip() == "4"]
    assert len(cells) == 2, (row_name, len(cells))
    return f"{sum(float(cell[6]) for cell in cells) / 2:.0f} ms"


def megabytes(speed_lines: list[str], row_name: str) -> str:
    """The file size of a row of the speed tables (the only tables whose second column is a number)."""
    return next(line.split("|")[2].strip() for line in speed_lines if line.startswith(f"| {row_name} |") and line.split("|")[2].strip().replace(".", "").isdigit())


def class_rows(by_class: dict, model_key: str, masked: bool) -> list[str]:
    rows = []
    for name in sorted(by_class):
        entry = by_class[name]
        if entry["masked_by_default"] != masked:
            continue
        ours = [one(entry[rate][f"{model_key}, FP32"]) for rate in ("precision", "recall", "f1")]
        rows.append(f"| `{name}` | {WHAT[name]} | {ours[0]:.1f} | {ours[1]:.1f} | {ours[2]:.1f} | {100 * bardsai[name]['bardsai']['found']:.1f} |")
    return rows


def card(repo: str) -> str:
    model = MODELS[repo]
    key = model["key"]
    tables = json.loads((model["tables"] / "final_tables.json").read_text())
    speed_lines = (model["tables"] / "final_tables.md").read_text().splitlines()
    held = tables["gate_v2"]["held-out"]
    by_class = tables["indep_v2"]["by_class"]
    assert set(by_class) == set(WHAT) == set(bardsai), "the class lists differ"
    members = held["members"]
    file_rows = []
    for label, path, use in FILES:
        scores = members[f"student, {key}, {label}"][THRESHOLD]
        time = speed(speed_lines, f"{key}, {label}") if label != "FP16" else "-"
        file_rows.append(f"| `{path}` | {megabytes(speed_lines, f'{key}, {label}')} MB | {use} | {one(scores['precision']):.1f} | {one(scores['recall']):.1f} | {one(scores['f1']):.1f} | {time} |")
    reference = held["reference"]
    file_rows.append(f"| *bardsai (INT8), for comparison* | {megabytes(speed_lines, 'bardsai_v3_int8')} MB | CPU | {reference['precision']:.1f} | {reference['recall']:.1f} | {reference['f1']:.1f} | {speed(speed_lines, 'bardsai_v3_int8')} |")
    yes, no = class_rows(by_class, key, True), class_rows(by_class, key, False)
    head = ["| class | what it is | P | R | F1 | bardsai |", "|---|---|---|---|---|---|"]
    found = tables["indep_v2"]["default_found"][f"{key}, FP32"]
    return "\n".join([
        "---", "license: apache-2.0", "language:", *[f"  - {code}" for code in ("en", "fr", "es", "de", "it", "pt")], "library_name: onnx",
        "pipeline_tag: token-classification", f"base_model: jhu-clsp/{model['base']}", "datasets:", f"  - {ACCOUNT}/piily-dataset", "  - ai4privacy/pii-masking-openpii-1m", "  - nvidia/Nemotron-PII",
        "tags:", *[f"  - {tag}" for tag in ("pii", "privacy", "data-masking", "anonymization", "token-classification", "modernbert", "onnx", "multilingual")], "---", "",
        f"# {model['title']}", "",
        "Finds personal data (PII) in text, so that you can mask it: names, e-mails, phone numbers, addresses, IDs, bank data, passwords, health facts and more.", "",
        f"- **70 classes**, 6 languages: English, French, Spanish, German, Italian, Portuguese.",
        f"- {model['size']} Runs on a CPU. The smallest file is {megabytes(speed_lines, f'{key}, INT8')} MB.",
        "- Apache-2.0.", "",
        model["other_line"].format(account=ACCOUNT), "",
        "## Quick start", "",
        "```bash", "pip install onnxruntime==1.32.0 tokenizers==0.23.3 numpy==2.5.5 huggingface_hub", f"hf download {ACCOUNT}/{model['hf']} --local-dir {repo}", f"cd {repo}", "```", "",
        "```python", "from piily_onnx import PiiLy, mask", "", 'piily = PiiLy(".")',
        'text = "Dear Ms Keller, we will call +41 44 555 01 23 or write to anna.keller@example.com."',
        "spans = piily.detect(text)   # [(start, end, class), ...]", "print(spans)", "print(mask(text, spans))", "```", "",
        "```text", "{{OUTPUT}}", "```", "",
        "## Choose what to mask", "",
        f"The model knows 70 classes. If you change nothing, it masks {len(yes)} of them: the classes that point to one person or give access to something "
        f"(names, contact data, ID numbers, bank data, passwords). This is what **masked by default** means.",
        f"The other {len(no)} classes (for example `ORGANIZATION`, `DATE`, `AMOUNT`, `HEALTH_CONDITION`) are found too, but they are masked only when you ask for them:", "",
        "```python",
        'PiiLy(".", add=["ORGANIZATION", "DATE"])    # the default classes + these two',
        'PiiLy(".", remove=["POSTAL_CODE"])          # the default classes without this one',
        'PiiLy(".", classes="all")                   # all 70 classes',
        'PiiLy(".", classes=["EMAIL", "PHONE"])      # only these classes',
        'PiiLy(".", threshold=0.3)                   # default 0.5. Lower = misses less, masks more ordinary text',
        'PiiLy(".", onnx_file="onnx/model.onnx")     # another file of the table below',
        "```", "",
        "The two tables under \"Scores per class\" list all 70 classes.", "",
        "## Files", "",
        "| file | size | for | P | R | F1 | time per document |", "|---|---|---|---|---|---|---|", *file_rows, "",
        "- **P** (precision): of the text that the model masked, the share that was personal data. **R** (recall): of the personal data, the share that the model masked. "
        "**F1**: both in one number. All in %, higher is better.",
        "- Scores: 5 test sets that the model never saw in training (4 public, 1 of ours), default threshold 0.5.",
        "- Time: median of 200 real documents (about 270 tokens each), 4 CPU threads, Intel Xeon Platinum 8570.",
        "- bardsai = [`bardsai/eu-pii-anonimization-multilang-v3`](https://huggingface.co/bardsai/eu-pii-anonimization-multilang-v3), run by us on the same tests.",
        "- `model.safetensors` holds the same weights for PyTorch / transformers.", "",
        "## Scores per class", "",
        f"Test: 3,048 documents in the 6 languages with all 70 classes, threshold 0.5, file `onnx/model.onnx`. "
        f"With the default classes the model masks {found['mean']:.1f}% of the personal data of this test.",
        "The documents were written by an AI model for this project. They are not real documents, so real text can score lower.", "",
        "P, R and F1 are for the class itself, in %. **bardsai** = the share of the values of the class that bardsai masks. "
        "bardsai has other classes than ours, so a value counts when bardsai masks it with any of its labels, and there is no P for it.", "",
        f"### Masked by default ({len(yes)} classes)", "", *head, *yes, "",
        f"### Masked only when you ask ({len(no)} classes)", "", *head, *no, "",
        "## Good to know", "",
        "- Six languages only. Other languages were not tested.",
        f"- The training data is public: [piily-dataset](https://huggingface.co/datasets/{ACCOUNT}/piily-dataset), 72,461 documents.",
        "- The model was trained on synthetic text only (no real personal data): documents written by Claude models for this project, "
        "and rows of [OpenPII 1M](https://huggingface.co/datasets/ai4privacy/pii-masking-openpii-1m) and [Nemotron-PII](https://huggingface.co/datasets/nvidia/Nemotron-PII).",
        "- The INT8 file can give slightly different spans on another CPU type. The FP32 and FP16 files do not.",
        *[note.format(int8_recall=one(members[f"student, {key}, INT8"][THRESHOLD]["recall"]), fp32_recall=one(members[f"student, {key}, FP32"][THRESHOLD]["recall"]))
          for note in model["notes"]],
        "- A detector is not a guarantee. Add a human check where a miss causes harm.", "",
        "## Licence", "",
        f"Apache-2.0 (`LICENSE`). Credits for the base model [{model['base']}](https://huggingface.co/jhu-clsp/{model['base']}) (MIT) and the training data "
        "(OpenPII 1M by Ai4Privacy, Nemotron-PII by NVIDIA, both CC BY 4.0) are in `NOTICE`.", "",
    ])


if __name__ == "__main__":
    for repo in sys.argv[1:] or MODELS:
        (OUT / repo / "README.md").write_text(card(repo))
        print(repo, len(card(repo).splitlines()), "lines")
