# Food allergens and dietary regimes: reference data

Version `2026-12-22.1` (`holidayops_core.domain.allergens.TAXONOMY_VERSION`). Used by the
deterministic enrichment after extraction (ADR 021). The LLM schema and prompt are unchanged
(schema v5 is frozen).

## Sources

| Codes | Source | Content |
|---|---|---|
| `EU-1` … `EU-14` | Regulation (EU) No 1169/2011 on food information to consumers, **Annex II** (substances or products causing allergies or intolerances) | 14 categories, numbered in the Annex's order |
| `US-*` | US FDA major food allergens: Food Allergen Labeling and Consumer Protection Act (FALCPA, 2004) and FASTER Act (2021): **sesame is the 9th since 1 January 2023** | 9 allergens |
| `CA-*` | Health Canada, *Common food allergens* / priority food allergens (Food and Drug Regulations, enhanced labelling 2012) | priority allergens plus gluten sources |

### EU Annex II

| Code | Category |
|---|---|
| EU-1 | Cereals containing gluten (wheat, rye, barley, oats, spelt, kamut) |
| EU-2 | Crustaceans |
| EU-3 | Eggs |
| EU-4 | Fish |
| EU-5 | Peanuts |
| EU-6 | Soybeans |
| EU-7 | Milk (including lactose) |
| EU-8 | Nuts (tree nuts: almonds, hazelnuts, walnuts, cashews, pecans, Brazil nuts, pistachios, macadamias) |
| EU-9 | Celery |
| EU-10 | Mustard |
| EU-11 | Sesame seeds |
| EU-12 | Sulphur dioxide and sulphites (> 10 mg/kg or 10 mg/litre as SO2) |
| EU-13 | Lupin |
| EU-14 | Molluscs |

### US FDA (9)

`US-milk`, `US-eggs`, `US-fish`, `US-crustacean-shellfish`, `US-tree-nuts`, `US-peanuts`,
`US-wheat`, `US-soybeans`, `US-sesame`.

### Health Canada

`CA-eggs`, `CA-milk`, `CA-mustard`, `CA-peanuts`, `CA-crustaceans-molluscs`, `CA-fish`,
`CA-sesame`, `CA-soy`, `CA-sulphites`, `CA-tree-nuts`, `CA-wheat-triticale`, plus `CA-gluten`
(gluten sources: barley, oats, rye, triticale, wheat).

## Synonyms

The synonyms in English, French, German and Italian are in `domain/allergens.py`. For example,
"peanut / cacahuète / arachide / Erdnuss / arachidi" all map to `EU-5`, `US-peanuts` and
`CA-peanuts`.

- **Matching:** the text is lower-cased, accents are removed and ligatures folded ("cœliaque"
  becomes "coeliaque"). Terms are whole words with an optional plural, `*` marks a prefix
  (German compounds such as "Erdnussallergie"), and `!` marks an exact word only (German "Ei",
  never "ein" or "Eis").
- **Group words** ("nuts", "Nuss", "shellfish", "fruits de mer", "seafood") get the codes of
  every reading. "Nuts" gets peanuts and tree nuts; "shellfish" gets crustaceans and molluscs.
  A clarification with the guest is proposed. They are read only on the text that remains
  once the specific allergens are matched, so "tree nut" is not also read as "nut".
- **Coeliac disease** maps to the gluten codes, with the class `medical_condition`.
- **The lists are not exhaustive**, so an item may get no code. Coverage is reported by the
  benchmark.
- **Open Food Facts extension** (taxonomy version `2026-12-22.2`): 234 more synonyms (fish
  species, cheeses and dairy products, egg products, molluscs, tree-nut varieties, sulphite
  names) from the Open Food Facts allergens taxonomy, in
  `domain/allergen_synonyms_off.json`, appended after the hand-written ones. Licence ODbL 1.0,
  attribution in the file: *Contains data from Open Food Facts, available under the Open
  Database License.* Words that mean something else in hotel email are excluded, each with a
  reason ("lieu", "colin", "cod", "sole", "bleu", bare "cream"/"crème", "fruits secs"…).

## Dietary regimes

| `diet_code` | Synonyms (examples) | Shown in the F&B task |
|---|---|---|
| `vegan` | vegan, végétalien, vegano | no animal products (no meat, fish, dairy, eggs or honey) |
| `vegetarian` (lacto-ovo) | vegetarian, végétarien, vegetarisch, vegetariano | no meat or fish; dairy and eggs allowed |
| `pescatarian` | pescatarian, pescétarien, Pescetarier, pescetariano | no meat; fish and seafood allowed |
| `halal` | halal | certified meat, no pork, no alcohol in cooking |
| `kosher` | kosher, casher, koscher | certified meat, no pork or shellfish, meat and dairy kept separate, sealed certified meals may be required, no alcohol in cooking |
| `no_pork` | no pork, sans porc, kein Schweinefleisch, senza maiale | no pork or pork products |
| `no_beef` | no beef, sans bœuf, kein Rindfleisch, senza manzo | no beef or beef products |
| `no_alcohol` | no alcohol, sans alcool, kein Alkohol, senza alcol | none served and none in cooking |
| `other` | any other regime ("low-FODMAP", "senza glutine") | read the guest's wording |

**Strictness** is read from the quote and can be `strict`, `flexible` or `unknown`:
- `strict` cues: "strictly", "certified", "streng", "rigorosamente";
- `flexible` cues: "if possible", "-style is fine", "si possible", "wenn möglich", "se possibile".

Flexible cues are matched first, so "not strict" reads as flexible. When both kinds of cue
appear, strictness stays `strict` and a clarification is proposed. A certified diet (halal or
kosher) with unknown strictness also gets a clarification.

## Privacy

- **Halal and kosher reveal religious belief** (GDPR art. 9). Only the requirement is
  stored, never a religion, and none is inferred.
- **All diet items are health data**, including vegetarian, vegan and pescatarian, for
  simplicity. They are stored in `ops.traveller_health`, with the same access levels and
  audited reads (`docs/permissions.md`).
- **Purchasing** sees only anonymous counts per camp, diet code and night range
  (`domain/diet_counts.py`). A cell below 3 guests is shown as "1-2", with 2 to order, so it
  never matches one stay exactly.
- **Lead times for certified products** are reference data in `ops.diet_lead_time`, per camp
  (or a default for every camp) and diet code. Purchasing edits them through
  `PUT /v1/purchasing/lead-times`. Migration 0003 seeds 21 days for kosher and 14 days for
  halal, marked `is_assumption = true` (placeholders for the synthetic agency) until
  Purchasing sets them.
- **Fixed windows:** Purchasing can only ask for whole ISO weeks of one camp. These are
  non-overlapping cells, so subtracting two answers can never isolate a guest.
