"""Role x action x scope matrix, as code.

This is the single source of truth consumed by FastAPI and Django. It must match
docs/permissions.md: tests/permissions/test_matrix_doc.py parses the Markdown table and
fails on any difference.
"""

from dataclasses import dataclass
from datetime import timedelta
from types import MappingProxyType
from typing import Final

from holidayops_core.domain.enums import Department, Role
from holidayops_core.permissions.actions import Action, HealthAccess, Scope


@dataclass(frozen=True, slots=True)
class Grant:
    scope: Scope
    # None means every department; only meaningful for task actions.
    departments: frozenset[Department] | None = None


@dataclass(frozen=True, slots=True)
class HealthGrant:
    access: HealthAccess
    scope: Scope | None = None  # None when access is NONE


A = Grant(Scope.ALL)
C = Grant(Scope.OWN_CAMPS)


def _c(*departments: Department) -> Grant:
    return Grant(Scope.OWN_CAMPS, frozenset(departments))


def _a(*departments: Department) -> Grant:
    return Grant(Scope.ALL, frozenset(departments))


# F&B sees allergy details only around the stay (see docs/adr/016-health-data-access.md).
HEALTH_WINDOW_BEFORE_ARRIVAL: Final = timedelta(days=7)

_R = Role
_D = Department
_X = Action

MATRIX: Final = MappingProxyType(
    {
        _R.RESERVATIONS: MappingProxyType(
            {
                _X.REQUEST_CREATE: A,
                _X.REQUEST_VIEW: A,
                _X.REQUEST_VALIDATE: A,
                _X.DOSSIER_VIEW: A,
                _X.DOSSIER_EDIT: A,
                _X.TASK_VIEW: A,
                _X.QUOTE_VIEW: A,
                _X.QUOTE_CREATE: A,
                _X.RATE_VIEW: A,
            }
        ),
        _R.FNB: MappingProxyType(
            {
                _X.REQUEST_VIEW: C,
                _X.DOSSIER_VIEW: C,
                _X.TASK_VIEW: _c(_D.FNB),
                _X.TASK_UPDATE: _c(_D.FNB),
            }
        ),
        _R.HOUSEKEEPING: MappingProxyType(
            {
                _X.REQUEST_VIEW: C,
                _X.DOSSIER_VIEW: C,
                _X.TASK_VIEW: _c(_D.HOUSEKEEPING),
                _X.TASK_UPDATE: _c(_D.HOUSEKEEPING),
            }
        ),
        _R.ACTIVITIES: MappingProxyType(
            {
                _X.REQUEST_VIEW: C,
                _X.DOSSIER_VIEW: C,
                _X.TASK_VIEW: _c(_D.ACTIVITIES),
                _X.TASK_UPDATE: _c(_D.ACTIVITIES),
            }
        ),
        _R.GUEST_RELATIONS: MappingProxyType(
            {
                _X.REQUEST_VIEW: A,
                _X.DOSSIER_VIEW: A,
                _X.TASK_VIEW: _a(_D.GUEST_RELATIONS),
                _X.TASK_UPDATE: _a(_D.GUEST_RELATIONS),
                _X.QUOTE_VIEW: A,
            }
        ),
        _R.FINANCE: MappingProxyType(
            {
                _X.DOSSIER_VIEW: A,
                _X.TASK_VIEW: _a(_D.FINANCE),
                _X.TASK_UPDATE: _a(_D.FINANCE),
                _X.QUOTE_VIEW: A,
                _X.QUOTE_CREATE: A,
                _X.INVOICE_VIEW: A,
                # Read-only: check invoices against contracts (never approve rates).
                _X.RATE_VIEW: A,
                _X.RECON_VIEW: A,
                _X.RECON_HANDLE: A,
            }
        ),
        _R.PURCHASING: MappingProxyType(
            {
                _X.TASK_VIEW: _c(_D.LOGISTICS),
                _X.TASK_UPDATE: _c(_D.LOGISTICS),
                _X.RATE_VIEW: A,
                _X.RATE_APPROVE: A,
                _X.HEADCOUNT_VIEW: A,
                _X.DIET_COUNT_VIEW: A,
                _X.LEAD_TIME_EDIT: A,
            }
        ),
        _R.CAMP_MANAGER: MappingProxyType(
            {
                _X.REQUEST_VIEW: C,
                _X.REQUEST_VALIDATE: C,
                _X.DOSSIER_VIEW: C,
                _X.DOSSIER_EDIT: C,
                _X.TASK_VIEW: C,
                _X.TASK_UPDATE: C,
                _X.QUOTE_VIEW: C,
                _X.RATE_VIEW: C,
                _X.RECON_VIEW: C,
                _X.HEADCOUNT_VIEW: C,
                _X.AUDIT_VIEW: C,
            }
        ),
        _R.ADMIN: MappingProxyType(
            {
                _X.USER_MANAGE: A,
                _X.AUDIT_VIEW: A,
            }
        ),
    }
)

HEALTH_MATRIX: Final = MappingProxyType(
    {
        _R.RESERVATIONS: HealthGrant(HealthAccess.FULL, Scope.ALL),
        _R.FNB: HealthGrant(HealthAccess.TIME_BOUND, Scope.OWN_CAMPS),
        _R.HOUSEKEEPING: HealthGrant(HealthAccess.FLAG, Scope.OWN_CAMPS),
        _R.ACTIVITIES: HealthGrant(HealthAccess.FLAG, Scope.OWN_CAMPS),
        _R.GUEST_RELATIONS: HealthGrant(HealthAccess.NONE),
        _R.FINANCE: HealthGrant(HealthAccess.NONE),
        _R.PURCHASING: HealthGrant(HealthAccess.NONE),
        _R.CAMP_MANAGER: HealthGrant(HealthAccess.FULL, Scope.OWN_CAMPS),
        # The admin manages accounts but has no automatic access to sensitive data.
        _R.ADMIN: HealthGrant(HealthAccess.NONE),
    }
)
