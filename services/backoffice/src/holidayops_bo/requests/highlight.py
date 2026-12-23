"""Split an email body into segments for highlighting quotes (pure; templates escape text).

Each span is (start, end, kind, label). Where spans overlap, the stronger kind wins:
injection text first (a value quoted from it is tainted), then health, then field quotes.
Spans outside the text or empty are ignored.
"""

from collections.abc import Iterable
from dataclasses import dataclass

PRIORITY = {"injection": 3, "health": 2, "field": 1}


@dataclass(frozen=True)
class Segment:
    text: str
    kind: str | None = None  # None: plain text
    label: str = ""


def segments(text: str, spans: Iterable[tuple[int, int, str, str]]) -> list[Segment]:
    n = len(text)
    owner: list[tuple[int, str, str] | None] = [None] * n
    for start, end, kind, label in spans:
        if not (0 <= start < end <= n) or kind not in PRIORITY:
            continue
        rank = PRIORITY[kind]
        for i in range(start, end):
            current = owner[i]
            if current is None or rank > current[0]:
                owner[i] = (rank, kind, label)
    out: list[Segment] = []
    i = 0
    while i < n:
        j = i
        while j < n and owner[j] == owner[i]:
            j += 1
        tag = owner[i]
        out.append(Segment(text[i:j], tag[1], tag[2]) if tag else Segment(text[i:j]))
        i = j
    return out
