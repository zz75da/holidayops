"""The fictional "Savanna Collection" camps, as framework-free reference data.

The API seed (``safariops_api.seed.CAMPS``) holds the full specification; a test keeps the two
in sync. This module only carries what the extraction prompt, the email generator and the
rules engine need: code, name, region and yearly closure.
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
    CampEntry("KOP", "Savanna Kopje Camp", "Serengeti", None, ("Kopje Camp", "the Kopje camp")),
    CampEntry(
        "MIG",
        "Savanna Migration Camp",
        "Serengeti",
        ((4, 1), (11, 30)),
        ("Migration Camp", "your migration camp"),
    ),
    CampEntry("BAO", "Savanna Baobab Camp", "Tarangire", None, ("Baobab Camp", "the Baobab")),
    CampEntry(
        "SWP", "Savanna Swamp Camp", "Tarangire", ((4, 1), (5, 31)), ("Swamp Camp", "Swamp camp")
    ),
    CampEntry("CRT", "Savanna Crater Lodge", "Ngorongoro", None, ("Crater Lodge", "crater lodge")),
    CampEntry(
        "RIV", "Savanna River Camp", "Mara", ((3, 15), (5, 31)), ("River Camp", "the river camp")
    ),
)

CAMPS_BY_CODE = {c.code: c for c in CAMPS}
