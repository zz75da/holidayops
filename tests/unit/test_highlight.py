"""Quote highlighting for the Requests screen (pure function, no Django)."""

from holidayops_bo.requests.highlight import Segment, segments


def test_plain_text_and_spans() -> None:
    text = "we are 2 adults, nut allergy"
    out = segments(text, [(7, 15, "field", "adults"), (17, 28, "health", "allergy")])
    assert out == [
        Segment("we are "),
        Segment("2 adults", "field", "adults"),
        Segment(", "),
        Segment("nut allergy", "health", "allergy"),
    ]
    assert "".join(s.text for s in out) == text


def test_stronger_kind_wins_on_overlap_and_bad_spans_are_ignored() -> None:
    text = "abcdefghij"
    out = segments(
        text,
        [
            (0, 6, "field", "f"),
            (4, 10, "injection", "ai"),
            (2, 3, "health", "h"),
            (8, 20, "field", "out of range"),
            (5, 5, "field", "empty"),
            (0, 2, "other", "x"),
        ],
    )
    assert out == [
        Segment("ab", "field", "f"),
        Segment("c", "health", "h"),
        Segment("d", "field", "f"),
        Segment("efghij", "injection", "ai"),
    ]
    assert segments("", []) == []
