"""Enumerations of the HolidayOps domain.

Values are stable strings: they are stored in PostgreSQL, carried in JWT claims and
used as keys in docs/permissions.md. Never rename a value without a migration.
"""

from enum import StrEnum


class Role(StrEnum):
    RESERVATIONS = "reservations"
    FNB = "fnb"
    HOUSEKEEPING = "housekeeping"
    ACTIVITIES = "activities"
    GUEST_RELATIONS = "guest_relations"
    FINANCE = "finance"
    PURCHASING = "purchasing"
    CAMP_MANAGER = "camp_manager"
    ADMIN = "admin"


class Department(StrEnum):
    """Department owning a service task (one work queue per department and camp)."""

    FNB = "fnb"
    HOUSEKEEPING = "housekeeping"
    ACTIVITIES = "activities"
    LOGISTICS = "logistics"
    GUEST_RELATIONS = "guest_relations"
    FINANCE = "finance"


class CampStatus(StrEnum):
    OPEN = "open"
    SEASONAL = "seasonal"  # closed between closed_from / closed_to every year
    CLOSED = "closed"


class SeasonKind(StrEnum):
    LOW = "low"
    MID = "mid"
    HIGH = "high"
    PEAK = "peak"


class ChannelKind(StrEnum):
    DIRECT = "direct"
    AGENT = "agent"  # rack rate minus commission
    DMC = "dmc"  # net rate
    PROMOTION = "promotion"


class RequestStatus(StrEnum):
    RECEIVED = "received"
    NEEDS_REVIEW = "needs_review"
    VALIDATED = "validated"
    REJECTED = "rejected"


class RequestCategory(StrEnum):
    NEW_BOOKING = "new_booking"
    MODIFICATION = "modification"
    CANCELLATION = "cancellation"
    BILLING_QUESTION = "billing_question"
    OTHER = "other"


class DossierStatus(StrEnum):
    DRAFT = "draft"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class SegmentKind(StrEnum):
    STAY = "stay"
    FLIGHT = "flight"
    TRANSFER = "transfer"
    ACTIVITY = "activity"


class TaskStatus(StrEnum):
    # Created but held: a severe allergy is confirmed with the guest before arrival (R017).
    PENDING_GUEST_CONFIRMATION = "pending_guest_confirmation"
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"


class TaskPriority(StrEnum):
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class HealthKind(StrEnum):
    """Health and dietary data. Allergies and intolerances are health data (GDPR art. 9)."""

    ALLERGY = "allergy"
    INTOLERANCE = "intolerance"
    DIETARY_PREFERENCE = "dietary_preference"
    MOBILITY = "mobility"


class Severity(StrEnum):
    MILD = "mild"
    MODERATE = "moderate"
    SEVERE = "severe"
    ANAPHYLACTIC = "anaphylactic"
    UNKNOWN = "unknown"


class HealthClass(StrEnum):
    """Normalized class of a health item, derived from the verified quote (never the model)."""

    FOOD_ALLERGY = "food_allergy"
    FOOD_INTOLERANCE = "food_intolerance"
    MEDICAL_CONDITION = "medical_condition"  # coeliac disease, PKU, diabetes...
    DIETARY_PREFERENCE = "dietary_preference"
    OTHER_HEALTH = "other_health"


class DietCode(StrEnum):
    """Dietary regime. Halal and kosher reveal belief (GDPR art. 9): stored as health data."""

    VEGETARIAN = "vegetarian"  # lacto-ovo
    VEGAN = "vegan"
    PESCATARIAN = "pescatarian"
    HALAL = "halal"
    KOSHER = "kosher"
    NO_PORK = "no_pork"
    NO_BEEF = "no_beef"
    NO_ALCOHOL = "no_alcohol"
    OTHER = "other"


class DietStrictness(StrEnum):
    STRICT = "strict"
    FLEXIBLE = "flexible"
    UNKNOWN = "unknown"
