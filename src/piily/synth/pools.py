"""Build per-country pools of names, places and companies for the TRAINING data.

    PYTHONPATH=src python -m piily.synth.pools --model claude-sonnet-5-5

The test set takes its names and places from the Faker library. Training data takes them
from these pools instead, so a model cannot score well on the test set by remembering
values. Each pool is asked from Claude in small strata (era, region, origin), which gives
more variety than one long list. Output: data/synth/pools/<country>.json. Finished
countries are skipped on a rerun.
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic

ROOT = Path(__file__).resolve().parents[3]
POOLS = ROOT / "data" / "synth" / "pools"
ALLOWED_MODELS = {"claude-haiku-5-5", "claude-sonnet-5-5"}  # project rule

# country key -> (language, Faker locale for number formats, name shown to the model, sampling weight inside the language)
COUNTRIES = {
    "US": ("en", "en_US", "the United States", 4), "GB": ("en", "en_GB", "the United Kingdom", 3), "IE": ("en", "en_IE", "Ireland", 1),
    "AU": ("en", "en_AU", "Australia", 1), "CA": ("en", "en_CA", "English-speaking Canada", 1),
    "FR": ("fr", "fr_FR", "France", 6), "BE": ("fr", "fr_BE", "French-speaking Belgium", 1), "CH_FR": ("fr", "fr_CH", "French-speaking Switzerland", 1),
    "QC": ("fr", "fr_CA", "Quebec", 1),
    "ES": ("es", "es_ES", "Spain", 5), "MX": ("es", "es_MX", "Mexico", 2), "AR": ("es", "es_AR", "Argentina", 1), "CO": ("es", "es_CO", "Colombia", 1),
    "DE": ("de", "de_DE", "Germany", 6), "AT": ("de", "de_AT", "Austria", 1), "CH_DE": ("de", "de_CH", "German-speaking Switzerland", 1),
    "IT": ("it", "it_IT", "Italy", 1),
    "PT": ("pt", "pt_PT", "Portugal", 1), "BR": ("pt", "pt_BR", "Brazil", 1),
}

ERAS = ["people born between 1940 and 1965", "people born between 1965 and 1990", "people born between 1990 and 2010"]
STRATA: dict[str, list[str]] = {
    "given_female": [f"female given names common among {era}" for era in ERAS] + [
        "female given names that are regional, traditional or less common, including double given names as written locally",
        "female given names common among residents whose families came from other countries (use the mix of origins typical for this country)"],
    "given_male": [f"male given names common among {era}" for era in ERAS] + [
        "male given names that are regional, traditional or less common, including double given names as written locally",
        "male given names common among residents whose families came from other countries (use the mix of origins typical for this country)"],
    "surname": [
        "the most common surnames",
        "regional and less common surnames from different regions",
        "surnames with particles, prefixes, hyphens or two parts, as people in this country really write them",
        "surnames of foreign origin that are common in this country (use the mix of origins typical for this country)"],
    "street": [
        "typical street names, each with its street-type word in the local form and order (no house number, no town)",
        "less common address lines: squares, lanes, quays, housing estates, hamlets, rural roads (no house number, no town)"],
    "company": [
        "invented but realistic names of small local businesses of many trades",
        "invented but realistic names of mid-size and large companies, with the legal form used in this country",
        "invented but realistic names of public bodies, schools, clinics, associations and clubs"],
    "email_domain": ["domain names of consumer e-mail providers and internet providers that people in this country really use"],
    "word_name": ["ordinary words of the country's language (nouns, adjectives, month or plant names) that are spelled like a given name or a surname; give the word in lower case"],
}
PLACE_STRATA = ["large cities", "mid-size towns", "small towns and villages"]

LIST_SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "string"}}}, "required": ["items"], "additionalProperties": False}
PLACE_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object",
        "properties": {"city": {"type": "string"}, "postcode": {"type": "string"}, "region": {"type": "string"}},
        "required": ["city", "postcode", "region"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}
SYSTEM = "You build reference lists for a data generator. Give real-world, natural entries as people in that country write them, with correct local spelling and accents. No duplicates, no explanations."


def ask(client: anthropic.Anthropic, model: str, prompt: str, schema: dict) -> list:
    response = client.messages.create(
        model=model, max_tokens=8000, system=SYSTEM, messages=[{"role": "user", "content": prompt}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
    )
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"stop_reason {response.stop_reason} for prompt: {prompt[:80]}")
    return json.loads(next(block.text for block in response.content if block.type == "text"))["items"]


def build_country(client: anthropic.Anthropic, model: str, key: str, per_call: int) -> dict:
    _, _, country, _ = COUNTRIES[key]
    jobs = [(category, f"List {per_call} {stratum} in {country}.", LIST_SCHEMA) for category, strata in STRATA.items() for stratum in strata]
    jobs += [("place", f"List {per_call} {stratum} in {country}, spread over all regions. For each give the place name, one real postal code of that place in the local format, "
              "and the region, state, province or county abbreviation that people write in a postal address there (empty if none is written).", PLACE_SCHEMA) for stratum in PLACE_STRATA]
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda job: ask(client, model, job[1], job[2]), jobs))
    pools: dict[str, list] = {}
    for (category, _, _), items in zip(jobs, answers, strict=True):
        seen = pools.setdefault(category, [])
        for item in items:
            cleaned = {k: v.strip() for k, v in item.items()} if isinstance(item, dict) else item.strip()
            if cleaned and cleaned not in seen:
                seen.append(cleaned)
    return pools


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", required=True, choices=sorted(ALLOWED_MODELS))
    parser.add_argument("--per-call", type=int, default=70)
    args = parser.parse_args()
    POOLS.mkdir(parents=True, exist_ok=True)
    client = anthropic.Anthropic(max_retries=6)
    for key in COUNTRIES:
        path = POOLS / f"{key}.json"
        if path.exists():
            continue
        pools = build_country(client, args.model, key, args.per_call)
        path.write_text(json.dumps({"country": key, "model": args.model, "pools": pools}, ensure_ascii=False, indent=1))
        print(key, {category: len(items) for category, items in pools.items()}, flush=True)


if __name__ == "__main__":
    main()
