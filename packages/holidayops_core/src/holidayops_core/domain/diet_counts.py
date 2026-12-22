"""Anonymous diet counts for Purchasing, in fixed weekly cells (ADR 021).

Purchasing never sees a dossier, a name or a health item: only, per camp, diet code and ISO
week (Monday to Sunday), how many guests follow that diet and their guest-nights, e.g.
"3 halal, Southern Cross Kookaburra Point Resort, week 2027-W11". This feeds supply
forecasting (phase 5).

Two protections against singling out one guest (halal and kosher reveal belief, GDPR art. 9):

- **k-anonymity (k = 3):** a cell with fewer than 3 guests shows the band "1-2", hides its
  guest-nights and gives the band's top as the quantity to order;
- **no differencing:** the only windows are whole ISO weeks of one camp. Cells never overlap,
  so subtracting two answers yields whole cells, never a part of one (no arbitrary date
  ranges, no cross-camp totals).
"""

import re
from collections import defaultdict
from collections.abc import Hashable, Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from holidayops_core.domain.enums import DietCode

MIN_CELL = 3
MAX_WEEKS = 13
_ISO_WEEK = re.compile(r"^(\d{4})-W(\d{2})$")


@dataclass(frozen=True)
class DietStay:
    """One traveller's diet over one stay (input; never shown to Purchasing)."""

    traveller: Hashable  # opaque key: a guest is counted once per cell
    camp_code: str
    check_in: date
    check_out: date  # departure day: no night
    diet_code: DietCode


@dataclass(frozen=True)
class WeeklyDietCount:
    camp_code: str
    diet_code: DietCode
    week: str  # ISO week, e.g. "2027-W11"
    week_start: date  # Monday
    week_end: date  # Sunday
    guests: str  # exact count, or "1-2" below the minimum cell size
    guest_nights: int | None  # hidden (None) below the minimum cell size
    order_for_guests: int  # guests to buy for (the band's top for small cells)


def parse_iso_week(value: str) -> date:
    """Monday of an ISO week written "YYYY-Www"; ValueError otherwise."""
    match = _ISO_WEEK.match(value)
    if not match:
        raise ValueError("week must be an ISO week such as 2027-W11")
    return date.fromisocalendar(int(match[1]), int(match[2]), 1)


def iso_week(monday: date) -> str:
    year, week, _ = monday.isocalendar()
    return f"{year}-W{week:02d}"


def weekly_diet_counts(
    stays: Iterable[DietStay],
    camp_code: str,
    first_week: date,
    weeks: int = 1,
    min_cell: int = MIN_CELL,
) -> list[WeeklyDietCount]:
    """One cell per diet and ISO week of one camp, for ``weeks`` weeks from ``first_week``."""
    if first_week.isoweekday() != 1:
        raise ValueError("first_week must be a Monday (whole ISO weeks only)")
    if not 1 <= weeks <= MAX_WEEKS:
        raise ValueError(f"weeks must be between 1 and {MAX_WEEKS}")
    if min_cell < 1:
        raise ValueError("min_cell must be at least 1")
    end = first_week + timedelta(weeks=weeks)
    guests: dict[tuple[date, DietCode], set[Hashable]] = defaultdict(set)
    nights: dict[tuple[date, DietCode], int] = defaultdict(int)
    for stay in stays:
        if stay.camp_code != camp_code:
            continue
        night = max(stay.check_in, first_week)
        while night < min(stay.check_out, end):
            monday = night - timedelta(days=night.weekday())
            guests[(monday, stay.diet_code)].add(stay.traveller)
            nights[(monday, stay.diet_code)] += 1
            night += timedelta(days=1)
    out: list[WeeklyDietCount] = []
    for (monday, diet), people in sorted(guests.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        count = len(people)
        small = count < min_cell
        out.append(
            WeeklyDietCount(
                camp_code=camp_code,
                diet_code=diet,
                week=iso_week(monday),
                week_start=monday,
                week_end=monday + timedelta(days=6),
                guests=f"1-{min_cell - 1}" if small else str(count),
                guest_nights=None if small else nights[(monday, diet)],
                order_for_guests=min_cell - 1 if small else count,
            )
        )
    return out
