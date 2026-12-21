"""SQLAlchemy models. Importing this package registers every table on Base.metadata."""

from safariops_api.models.audit import AuditEvent
from safariops_api.models.base import Base
from safariops_api.models.operations import (
    Dossier,
    DossierSegment,
    InboundEmail,
    Request,
    RequestHealth,
    ServiceTask,
    dossier_traveller,
)
from safariops_api.models.people import Client, Traveller, TravellerHealth
from safariops_api.models.reference import (
    Activity,
    Camp,
    CampClosure,
    RoomType,
    SalesChannel,
    Season,
)
from safariops_api.models.security import ServiceAccount

__all__ = [
    "Activity",
    "AuditEvent",
    "Base",
    "Camp",
    "CampClosure",
    "Client",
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
    "Traveller",
    "TravellerHealth",
    "dossier_traveller",
]
