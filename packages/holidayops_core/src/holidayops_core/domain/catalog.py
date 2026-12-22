"""The fictional "Southern Cross Collection" resorts, as framework-free reference data.

The API seed (``holidayops_api.seed.CAMPS``) holds the full specification; a test keeps the two
in sync. This module only carries what the extraction prompt, the email generator and the
rules engine need: code, name, region and yearly closure. The code identifier ``camp`` is kept
for every resort (holiday centre) of the collection.
"""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class CampEntry:
    code: str
    name: str
    region: str
    # Yearly closure ((month, day), (month, day)), inclusive; None when open all year.
    closure: tuple[tuple[int, int], tuple[int, int]] | None = None
    aliases: tuple[str, ...] = ()

    def closures_between(self, start: date, end: date) -> tuple[tuple[date, date], ...]:
        """Concrete closed periods overlapping [start, end]."""
        if self.closure is None:
            return ()
        (m1, d1), (m2, d2) = self.closure
        periods = []
        for year in range(start.year - 1, end.year + 1):
            a, b = date(year, m1, d1), date(year, m2, d2)
            if b < a:  # wraps over the new year
                b = date(year + 1, m2, d2)
            if a <= end and b >= start:
                periods.append((a, b))
        return tuple(periods)

    def is_closed(self, day: date) -> bool:
        return any(a <= day <= b for a, b in self.closures_between(day, day))


CAMPS: tuple[CampEntry, ...] = (
    CampEntry(
        "KOP",
        "Southern Cross Kookaburra Point Resort",
        "New South Wales",
        None,
        ("Kookaburra Point Resort", "the Kookaburra Point resort"),
    ),
    CampEntry(
        "MIG",
        "Southern Cross Mirrabook Gorge Resort",
        "New South Wales",
        ((4, 1), (11, 30)),
        ("Mirrabook Gorge Resort", "your Mirrabook Gorge resort"),
    ),
    CampEntry(
        "BAO",
        "Southern Cross Boab Resort",
        "Western Australia",
        None,
        ("Boab Resort", "the Boab"),
    ),
    CampEntry(
        "SWP",
        "Southern Cross Swan Park Resort",
        "Western Australia",
        ((4, 1), (5, 31)),
        ("Swan Park Resort", "Swan Park resort"),
    ),
    CampEntry(
        "CRT",
        "Southern Cross Crater Lakes Resort",
        "Queensland",
        None,
        ("Crater Lakes Resort", "crater lakes resort"),
    ),
    CampEntry(
        "RIV",
        "Southern Cross Riverina Resort",
        "Murray River",
        ((3, 15), (5, 31)),
        ("Riverina Resort", "the Riverina resort"),
    ),
)

CAMPS_BY_CODE = {c.code: c for c in CAMPS}
