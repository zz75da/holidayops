"""Anonymous diet counts for Purchasing (ADR 021).

Purchasing never sees a dossier, a name or a health item: only counts of guests per camp,
diet code and night range, e.g. "3 halal, Savanna Kopje Camp, 12-16 March", with a lead-time
note for certified products to remote camps. This feeds supply forecasting (phase 6).

Small cells can single out one guest (and halal or kosher reveal belief, GDPR art. 9), so a
count below ``min_cell`` is shown as a band ("1-2") with the band's top as the quantity to
order: enough to buy for, never an exact match to one stay.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from safariops_core.domain.allergens import CERTIFIED_LEAD_TIME_DAYS
from safariops_core.domain.enums import DietCode

MIN_CELL = 3


@dataclass(frozen=True)
class DietStay:
    """One traveller's diet over a stay (input; never shown to Purchasing)."""

    camp_code: str
    check_in: date
    check_out: date  # departure day: no night, no meal plan beyond breakfast counted
    diet_code: DietCode


@dataclass(frozen=True)
class DietCount:
    camp_code: str
    diet_code: DietCode
    first_night: date
    last_night: date
    guests: str  # exact count, or a band such as "1-2" below the minimum cell size
    order_for: int  # guests to buy for (the band's top for small cells)
    lead_time_note: str | None = None


def _band(count: int, min_cell: int) -> tuple[str, int]:
    if count >= min_cell:
        return str(count), count
    return f"1-{min_cell - 1}", min_cell - 1


def diet_counts(stays: Iterable[DietStay], min_cell: int = MIN_CELL) -> list[DietCount]:
    """Guests per camp, diet and night, merged into ranges of consecutive equal counts."""
    if min_cell < 1:
        raise ValueError("min_cell must be at least 1")
    nightly: dict[tuple[str, DietCode], dict[date, int]] = defaultdict(lambda: defaultdict(int))
    for stay in stays:
        night = stay.check_in
        while night < stay.check_out:
            nightly[(stay.camp_code, stay.diet_code)][night] += 1
            night += timedelta(days=1)
    out: list[DietCount] = []
    for (camp, diet), nights in sorted(nightly.items()):
        lead = CERTIFIED_LEAD_TIME_DAYS.get(diet)
        note = (
            f"certified {diet.value} products: order at least {lead} days before the first "
            "night (remote camp)"
            if lead
            else None
        )
        days = sorted(nights)
        start = prev = days[0]
        for day in [*days[1:], None]:
            if day is not None and day == prev + timedelta(days=1) and nights[day] == nights[prev]:
                prev = day
                continue
            guests, order_for = _band(nights[start], min_cell)
            out.append(DietCount(camp, diet, start, prev, guests, order_for, note))
            if day is not None:
                start = prev = day
    return out
