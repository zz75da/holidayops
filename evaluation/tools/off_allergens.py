"""Open Food Facts allergen synonyms: list the candidates our lexicon does not already cover.

    uv run python evaluation/tools/off_allergens.py

Fetches the allergens taxonomy (names and synonyms, EN/FR/DE/IT) from the Open Food Facts
API (database licence: ODbL 1.0) into data/external/off/ (gitignored) and prints, per
allergen, the synonyms that no existing synonym matches. Candidates are reviewed by hand;
the accepted ones go to ``domain/allergen_synonyms_off.json`` with attribution. Downloaded
data is untrusted: parsed as data, never executed.
"""

import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from holidayops_core.domain.allergens import BASE_ALLERGENS
from holidayops_core.extraction.enrichment import compile_terms, normalise_text

OUT = Path("data/external/off/allergens-api.json")
API = "https://world.openfoodfacts.org/api/v2/taxonomy"
USER_AGENT = "holidayops-eval/1.0"
LANGS = ("en", "fr", "de", "it")
# OFF entry -> our allergen key (the 14 EU Annex II allergens).
OFF_TO_KEY = {
    "en:gluten": "gluten",
    "en:crustaceans": "crustaceans",
    "en:eggs": "eggs",
    "en:fish": "fish",
    "en:peanuts": "peanuts",
    "en:soybeans": "soy",
    "en:milk": "milk",
    "en:nuts": "tree_nuts",
    "en:celery": "celery",
    "en:mustard": "mustard",
    "en:sesame-seeds": "sesame",
    "en:sulphur-dioxide-and-sulphites": "sulphites",
    "en:lupin": "lupin",
    "en:molluscs": "molluscs",
}


def fetch() -> dict[str, dict[str, object]]:
    query = urllib.parse.urlencode(
        {"tagtype": "allergens", "tags": ",".join(OFF_TO_KEY), "fields": "name,synonyms",
         "lc": ",".join(LANGS)}
    )  # fmt: skip
    request = urllib.request.Request(f"{API}?{query}", headers={"User-Agent": USER_AGENT})  # noqa: S310
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310  # nosec B310
        data: dict[str, dict[str, object]] = json.loads(response.read())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return data


def candidates(data: dict[str, dict[str, object]]) -> dict[str, dict[str, list[str]]]:
    every = compile_terms(s for a in BASE_ALLERGENS for s in a.synonyms)
    out: dict[str, dict[str, list[str]]] = {}
    for entry, key in OFF_TO_KEY.items():
        synonyms = data.get(entry, {}).get("synonyms", {})
        if not isinstance(synonyms, dict):
            raise TypeError(f"{entry}: synonyms is not an object")
        for lang in LANGS:
            new = sorted(
                {
                    normalise_text(s)
                    for s in synonyms.get(lang, [])
                    if not every.search(normalise_text(s))
                }
            )
            if new:
                out.setdefault(key, {})[lang] = new
    return out


def main() -> int:
    data = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else fetch()
    print(json.dumps(candidates(data), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
