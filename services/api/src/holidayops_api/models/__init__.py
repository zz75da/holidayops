"""SQLAlchemy models. Importing this package registers every table on Base.metadata."""

from holidayops_api.models.audit import AuditEvent
from holidayops_api.models.base import Base
from holidayops_api.models.operations import (
    DietaryAggregate,
    DietLeadTime,
    Dossier,
    DossierSegment,
    InboundEmail,
    Request,
    RequestHealth,
    ServiceTask,
    ServiceTaskHealth,
    dossier_traveller,
)
from holidayops_api.models.people import Client, Traveller, TravellerHealth
from holidayops_api.models.reference import (
    Activity,
    Camp,
    CampClosure,
    RoomType,
    SalesChannel,
    Season,
)
from holidayops_api.models.security import ServiceAccount

__all__ = [
    "Activity",
    "AuditEvent",
    "Base",
    "Camp",
    "CampClosure",
    "Client",
    "DietLeadTime",
    "DietaryAggregate",
    "Dossier",
    "DossierSegment",
    "InboundEmail",
    "Request",
    "RequestHealth",
    "RoomType",
    "SalesChannel",
    "Season",
    "ServiceAccount",
    "ServiceTask",
    "ServiceTaskHealth",
    "Traveller",
    "TravellerHealth",
    "dossier_traveller",
]
