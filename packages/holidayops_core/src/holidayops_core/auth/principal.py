"""Authenticated caller of the API: a back-office user (JWT) or a service account (API key)."""

from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator

from holidayops_core.domain.enums import Role
from holidayops_core.permissions.actions import Action


class PrincipalKind(StrEnum):
    USER = "user"
    SERVICE = "service"


class Principal(BaseModel):
    model_config = ConfigDict(frozen=True)

    subject: str
    kind: PrincipalKind
    role: Role | None = None
    camps: frozenset[str] = frozenset()
    # Service accounts only: the actions their API key may perform (all camps).
    scopes: frozenset[Action] = frozenset()

    @model_validator(mode="after")
    def _check_kind(self) -> Self:
        if self.kind is PrincipalKind.USER and (self.role is None or self.scopes):
            raise ValueError("a user principal needs a role and no scopes")
        if self.kind is PrincipalKind.SERVICE and self.role is not None:
            raise ValueError("a service principal has scopes, not a role")
        return self

    @classmethod
    def user(cls, subject: str, role: Role, camps: set[str] | frozenset[str] = frozenset()) -> Self:
        return cls(subject=subject, kind=PrincipalKind.USER, role=role, camps=frozenset(camps))

    @classmethod
    def service(cls, subject: str, scopes: set[Action] | frozenset[Action]) -> Self:
        return cls(subject=subject, kind=PrincipalKind.SERVICE, scopes=frozenset(scopes))
