"""Service accounts (worker, Airflow, CRM sync) authenticated by scoped API keys."""

from datetime import datetime

from sqlalchemy import ARRAY, Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from holidayops_api.models.base import Base, Timestamps, UUIDPk


class ServiceAccount(UUIDPk, Timestamps, Base):
    __tablename__ = "service_account"

    name: Mapped[str] = mapped_column(String(60), unique=True)
    key_prefix: Mapped[str] = mapped_column(String(16), unique=True)  # public lookup part
    key_hash: Mapped[str] = mapped_column(String(255))  # argon2id of the secret part
    scopes: Mapped[list[str]] = mapped_column(ARRAY(String(40)))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
