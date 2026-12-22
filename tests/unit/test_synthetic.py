"""Synthetic email dataset, review sheet and the shared camp catalogue."""

import csv
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import pytest

from holidayops_api.seed import CAMPS as SEED_CAMPS
from holidayops_core.domain.catalog import CAMPS, CAMPS_BY_CODE
from holidayops_core.extraction.lexicon import health_mentions, numbers_in
from holidayops_core.synthetic import emails as data
from holidayops_core.synthetic import ood, review_sheet
from holidayops_core.synthetic.__main__ import main

DATASET = data.generate()


def test_dataset_is_deterministic_and_balanced() -> None:
    again = data.generate()
    assert [e.to_json() for e in again] == [e.to_json() for e in DATASET]
    assert len(DATASET) == 240
    assert Counter(e.language for e in DATASET) == {"en": 60, "fr": 60, "de": 60, "it": 60}
    assert Counter(e.split for e in DATASET) == {"dev": 60, "validation": 60, "test": 120}
    for lang in ("en", "fr", "de", "it"):
        splits = Counter(e.split for e in DATASET if e.language == lang)
        assert splits == {"dev": 15, "validation": 15, "test": 30}
    assert len({e.id for e in DATASET}) == 240
    assert data.generate(seed=1)[0].to_json() != DATASET[0].to_json()


def test_hard_cases_are_present() -> None:
    tags = Counter(t for e in DATASET for t in e.tags)
    for tag in ("derived_checkout", "implicit_pax", "quoted_thread", "negated_health",
                "distractor_dates", "typo", "no_accents", "lowercase", "closed_camp"):  # fmt: skip
        assert tags[tag] >= 3, tag


def test_categories_follow_the_plan() -> None:
    counts = Counter(e.fields["category"]["value"] for e in DATASET)
    for category, n in data.CATEGORY_PLAN:
        assert counts[category.value] == n * 4


def test_health_mentions_cover_every_gold_health_item() -> None:
    for e in DATASET:
        for item in e.health:
            assert health_mentions(item["quote"]), (e.id, item["quote"])


def test_negated_health_has_no_items_but_is_detected() -> None:
    negated = [e for e in DATASET if "negated_health" in e.tags]
    assert negated
    for e in negated:
        assert e.health == []
        assert health_mentions(e.source)


def test_stays_avoid_closures_unless_tagged() -> None:
    for e in DATASET:
        code, ci, co = (e.fields[k]["value"] for k in ("camp_code", "check_in", "check_out"))
        if not (code and ci and co):
            continue
        start, end = date.fromisoformat(ci), date.fromisoformat(co)
        nights = [start + timedelta(days=i) for i in range((end - start).days)]
        closed = any(CAMPS_BY_CODE[code].is_closed(n) for n in nights)
        assert closed == ("closed_camp" in e.tags), e.id


def test_verify_rejects_a_bad_quote() -> None:
    bad = data.GoldEmail(**{**DATASET[0].__dict__, "fields": {"x": {"value": 1, "quote": "zz"}}})
    with pytest.raises(ValueError, match="not in source"):
        data.verify(bad)
    bad.fields = {"x": {"value": 1, "quote": None}}
    with pytest.raises(ValueError, match="has value"):
        data.verify(bad)
    bad.fields = {}
    bad.health = [{"quote": "nowhere"}]
    with pytest.raises(ValueError, match="health quote"):
        data.verify(bad)


def test_split_of_rejects_out_of_range() -> None:
    with pytest.raises(ValueError, match="beyond"):
        data.split_of(61)


def test_jsonl_round_trip(tmp_path: Path) -> None:
    paths = data.write_jsonl(DATASET, tmp_path)
    dev = list(data.read_jsonl(paths["dev"]))
    assert [e.to_json() for e in dev] == [e.to_json() for e in DATASET if e.split == "dev"]


def test_review_sheet_sample_is_stratified(tmp_path: Path) -> None:
    picked = review_sheet.sample(DATASET, n=40)
    assert len(picked) == 40
    assert Counter(e.language for e in picked) == {"en": 10, "fr": 10, "de": 10, "it": 10}
    for lang in ("en", "fr", "de", "it"):
        cats = {e.fields["category"]["value"] for e in picked if e.language == lang}
        assert len(cats) == 5

    path = review_sheet.write(picked, tmp_path / "sheet.csv")
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")  # BOM for Excel
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 40
    assert list(rows[0]) == list(review_sheet.COLUMNS)
    assert all(r["correct?"] == "" and r["comment"] == "" for r in rows)
    assert "category:" in rows[0]["extracted_labels"]


def test_ood_set_is_verified_and_marked_for_review(tmp_path: Path) -> None:
    emails = ood.load()
    assert len(emails) == 30
    assert {e.split for e in emails} == {"ood"}
    assert {e.language for e in emails} == {"en", "fr", "de", "it"}
    assert any("prompt_injection" in e.tags for e in emails)
    assert any("allergy_without_keyword" in e.tags for e in emails)
    path = review_sheet.write(emails[:2], tmp_path / "ood.csv", labels=["a", "b"])
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert rows[0]["source"] == review_sheet.OOD_SOURCE
    assert [r["extracted_labels"] for r in rows] == ["a", "b"]


def test_ood_loader_rejects_wrong_split(tmp_path: Path) -> None:
    raw = json.loads(ood.DEFAULT_PATH.read_text(encoding="utf-8"))[:1]
    raw[0]["split"] = "test"
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="split 'ood'"):
        ood.load(bad)


def test_format_labels_lists_absent_fields_and_health() -> None:
    text = review_sheet.format_labels(
        {"adults": {"value": 2, "quote": "two adults"}, "camp_code": {"value": None}},
        [{"kind": "allergy", "label": "peanut", "severity": "severe", "quote": "q"}],
    )
    assert 'adults: 2  <- "two adults"' in text
    assert "camp_code: -" in text
    assert "health: allergy / peanut / severe / ?" in text


def test_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["emails", "--out", str(tmp_path / "gen")]) == 0
    assert (tmp_path / "gen" / "dev.jsonl").exists()
    assert main(["review-sheet", "--out", str(tmp_path / "s.csv"), "-n", "8"]) == 0
    assert "8 generated + 30 OOD emails" in capsys.readouterr().out
    assert main(["review-sheet", "--out", str(tmp_path / "t.csv"), "--ood", "missing.json"]) == 0


def test_catalogue_matches_the_api_seed() -> None:
    assert [(c.code, c.name, c.region, c.closure) for c in CAMPS] == [
        (c.code, c.name, c.region, c.closure) for c in SEED_CAMPS
    ]


def test_closures_wrap_and_bound() -> None:
    mig = CAMPS_BY_CODE["MIG"]
    assert mig.is_closed(date(2027, 6, 1))
    assert not mig.is_closed(date(2027, 12, 1))
    assert CAMPS_BY_CODE["KOP"].closures_between(date(2027, 1, 1), date(2027, 12, 31)) == ()
    wrapping = data.CampEntry("TST", "Test", "x", ((12, 1), (1, 31)))
    assert wrapping.is_closed(date(2028, 1, 15))
    assert wrapping.is_closed(date(2027, 12, 24))
    assert not wrapping.is_closed(date(2027, 6, 1))


def test_lexicon_numbers() -> None:
    assert numbers_in("zwei Erwachsene und 1 Kind") == {1, 2}
    assert numbers_in("deux adultes") == {2}
    assert 2 in numbers_in("a couple")
