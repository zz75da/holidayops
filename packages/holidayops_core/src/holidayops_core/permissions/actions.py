"""Permission vocabulary: actions and scopes. See docs/permissions.md."""

from enum import StrEnum


class Action(StrEnum):
    REQUEST_CREATE = "request.create"
    REQUEST_VIEW = "request.view"
    REQUEST_VALIDATE = "request.validate"
    DOSSIER_VIEW = "dossier.view"
    DOSSIER_EDIT = "dossier.edit"
    TASK_VIEW = "task.view"
    TASK_UPDATE = "task.update"
    QUOTE_VIEW = "quote.view"
    QUOTE_CREATE = "quote.create"
    INVOICE_VIEW = "invoice.view"
    RATE_VIEW = "rate.view"
    RATE_APPROVE = "rate.approve"
    RECON_VIEW = "recon.view"
    RECON_HANDLE = "recon.handle"
    HEADCOUNT_VIEW = "headcount.view"
    DIET_COUNT_VIEW = "diet_count.view"  # anonymous weekly diet cells (ADR 021)
    LEAD_TIME_EDIT = "lead_time.edit"  # certified-product lead times (reference data)
    USER_MANAGE = "user.manage"
    AUDIT_VIEW = "audit.view"


class Scope(StrEnum):
    """Data perimeter of a grant: every camp, or only the camps listed in the token."""

    ALL = "all"
    OWN_CAMPS = "own_camps"


class HealthAccess(StrEnum):
    """What a role may see of health data (allergies, intolerances, dietary needs)."""

    FULL = "full"  # allergen, severity, notes; every read is audited
    TIME_BOUND = "time_bound"  # FULL from arrival - 7 days to departure, FLAG otherwise
    FLAG = "flag"  # only a boolean "dietary requirement to check"
    NONE = "none"  # nothing


class HealthView(StrEnum):
    """Resolved access for one principal, one stay, one day."""

    FULL = "full"
    FLAG = "flag"
    NONE = "none"
