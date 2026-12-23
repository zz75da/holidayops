"""Back-office users: a role and a list of authorised camps. Never deleted."""

from typing import Any

from django.contrib.auth.models import AbstractUser
from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import PermissionDenied
from django.db import models

from holidayops_core.auth.principal import Principal
from holidayops_core.domain.enums import Role


class User(AbstractUser):
    role = models.CharField(
        max_length=32,
        choices=[(r.value, r.value.replace("_", " ").title()) for r in Role],
    )
    camps = ArrayField(
        models.CharField(max_length=8),
        default=list,
        blank=True,
        help_text="Camp codes this user may see (used by camp-scoped roles).",
    )

    class Meta:
        db_table = "user"

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise PermissionDenied("Accounts are deactivated, never deleted.")

    @property
    def principal(self) -> Principal:
        return Principal.user(subject=self.username, role=Role(self.role), camps=set(self.camps))
