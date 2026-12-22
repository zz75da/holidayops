"""Aggregated, anonymous statistics (no names, ages or health data)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import bindparam, text

from holidayops_api.schemas import HeadcountOut
from holidayops_api.security.deps import SessionDep, require
from holidayops_core.auth.principal import Principal
from holidayops_core.permissions.actions import Action
from holidayops_core.permissions.policy import visible_camps

router = APIRouter(prefix="/stats", tags=["stats"])

MAX_DAYS = 366

# One row per camp and night: a stay from start_date to end_date (check-out) covers the
# nights start_date .. end_date - 1.
_HEADCOUNT_SQL = """
SELECT c.code AS camp_code,
       n.night::date AS night,
       SUM(s.pax_adults)::int AS adults,
       SUM(s.pax_children)::int AS children
FROM ops.dossier_segment s
JOIN ops.dossier d ON d.id = s.dossier_id
JOIN ops.camp c ON c.id = s.camp_id
CROSS JOIN LATERAL generate_series(
    GREATEST(s.start_date, :date_from),
    LEAST(s.end_date - 1, :date_to),
    interval '1 day'
) AS n(night)
WHERE s.kind = 'stay' AND d.status <> 'cancelled' {camp_filter}
GROUP BY c.code, n.night
ORDER BY c.code, n.night
"""


@router.get("/headcounts", response_model=list[HeadcountOut])
def headcounts(
    session: SessionDep,
    principal: Annotated[Principal, Depends(require(Action.HEADCOUNT_VIEW))],
    date_from: Annotated[date, Query()],
    date_to: Annotated[date, Query()],
) -> list[HeadcountOut]:
    if date_to < date_from or (date_to - date_from).days > MAX_DAYS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid date range")
    camps = visible_camps(principal, Action.HEADCOUNT_VIEW)
    params: dict[str, object] = {"date_from": date_from, "date_to": date_to}
    if camps is None:
        stmt = text(_HEADCOUNT_SQL.format(camp_filter=""))
    else:
        stmt = text(_HEADCOUNT_SQL.format(camp_filter="AND c.code IN :camps")).bindparams(
            bindparam("camps", expanding=True)
        )
        params["camps"] = sorted(camps) or [""]
    rows = session.execute(stmt, params).mappings()
    return [HeadcountOut(**row) for row in rows]
