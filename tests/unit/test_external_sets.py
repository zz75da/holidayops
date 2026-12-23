"""External evaluation sets: screening, fixed-seed sampling, Enron parsing, length statistics."""

from holidayops_core.evaluation import external


def _row(i: int, domain: str, text: str, source: str = "customer emails") -> dict[str, str]:
    return {"id": f"wf/{i:04d}", "domain": domain, "source": source, "state": text}


def test_split_subject() -> None:
    assert external.split_subject("Subject: Pool  \n\nDear team,\nhi") == ("Pool", "Dear team,\nhi")
    assert external.split_subject("Dear team,\nhi") == ("", "Dear team,\nhi")


def test_screens_booking_intents_and_health_mentions() -> None:
    assert external.exclusion_reason("I would like to cancel my reservation") == "booking intent"
    assert external.exclusion_reason("Request for an extension of my stay") == "booking intent"
    assert external.exclusion_reason("My mother uses a walker") == "health or dietary mention"
    assert external.exclusion_reason("I have a heart condition") == "health or dietary mention"
    assert external.exclusion_reason("The towel bar is loose in room 412") is None


def test_sample_is_fixed_tiered_and_screened() -> None:
    rows = [
        *(_row(i, "hospitality", f"Subject: Noise {i}\n\nThe AC rattles.") for i in range(5)),
        _row(10, "hospitality", "Subject: Stay\n\nPlease cancel my booking."),
        _row(11, "hospitality", "Subject: Food\n\nI am allergic to peanuts."),
        *(_row(20 + i, "telecom", f"Subject: Bill {i}\n\nCharged twice.") for i in range(5)),
        _row(30, "gaming", "Subject: Skin\n\nNew skin idea."),  # domain never sampled
        _row(31, "hospitality", "Chat: hello", source="live chat transcripts"),  # not an email
    ]
    sample, counts = external.select_negatives(rows, n=7)
    again, _ = external.select_negatives(list(reversed(rows)), n=7)
    assert [e.source_id for e in sample] == [e.source_id for e in again]  # order-independent
    assert [e.domain for e in sample] == ["hospitality"] * 5 + ["telecom"] * 2  # tiers in order
    assert {e.source_id for e in sample}.isdisjoint({"wf/0010", "wf/0011", "wf/0030", "wf/0031"})
    assert counts == {
        "emails": 12,
        "booking intent": 1,
        "health or dietary mention": 1,
        "eligible": 10,
    }
    assert sample[0].id == "ext-neg-001"
    assert sample[0].subject.startswith("Noise")
    assert sample[0].source == external.TASKSOURCE


def test_tightening_a_screen_only_replaces_the_removed_emails() -> None:
    rows = [_row(i, "hospitality", f"Subject: S{i}\n\nThe drain is slow.") for i in range(20)]
    before, _ = external.select_negatives(rows, n=5)
    removed = before[2].source_id
    flagged = [
        _row(int(r["id"][3:]), r["domain"], r["state"] + " I fell.") if r["id"] == removed else r
        for r in rows
    ]
    after, _ = external.select_negatives(flagged, n=5)
    kept = [e.source_id for e in before if e.source_id != removed]
    assert [e.source_id for e in after][:4] == kept
    assert removed not in {e.source_id for e in after}


def test_parse_enron_handles_folded_headers() -> None:
    text = (
        "Date: Thu, 25 Jan 2001 00:17:00 -0800 (PST)\nFrom: a@enron.com\nTo: b@enron.com,\n"
        "\tc@enron.com, d@enron.com\nSubject: Re: Draft\nBody: \nFirst line.\nSecond line."
    )
    assert external.parse_enron(text) == ("Re: Draft", "First line.\nSecond line.")
    assert external.parse_enron("just a body") == ("", "just a body")


def test_seeded_offsets_are_stable() -> None:
    first = external.seeded_offsets(1000, 5)
    assert first == external.seeded_offsets(1000, 5)
    assert first == sorted(first)
    assert len(set(first)) == 5


def test_distribution() -> None:
    d = external.distribution([100, 600, 900, 2500], [512, 2048])
    assert d["bins"] == {"0-511": 1, "512-2047": 2, ">=2048": 1}
    assert (d["min"], d["max"], d["n"]) == (100, 2500, 4)
    assert external.distribution([], [512]) == {"n": 0}
