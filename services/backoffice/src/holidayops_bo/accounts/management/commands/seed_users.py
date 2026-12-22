"""Create one demo account per role. Password: DEMO_USER_PASSWORD (generated in .env).

Idempotent: existing accounts are left untouched. The password is never printed.
"""

import os
from typing import Any

from django.contrib.auth.models import Permission
from django.core.management.base import BaseCommand, CommandError

from holidayops_bo.accounts.models import User
from holidayops_core.domain.enums import Role

DEMO_USERS: tuple[tuple[str, Role, list[str]], ...] = (
    ("resa", Role.RESERVATIONS, []),
    ("fnb.kop", Role.FNB, ["KOP"]),
    ("fnb.crt", Role.FNB, ["CRT"]),
    ("hk.kop", Role.HOUSEKEEPING, ["KOP"]),
    ("act.kop", Role.ACTIVITIES, ["KOP"]),
    ("guest", Role.GUEST_RELATIONS, []),
    ("finance", Role.FINANCE, []),
    ("purchasing", Role.PURCHASING, ["KOP", "BAO", "RIV"]),
    ("manager.kop", Role.CAMP_MANAGER, ["KOP"]),
    ("admin", Role.ADMIN, []),
)
ADMIN_PERMISSIONS = ("view_user", "add_user", "change_user")


class Command(BaseCommand):
    help = "Create demo users (one per role)."

    def handle(self, *args: Any, **options: Any) -> None:
        password = os.environ.get("DEMO_USER_PASSWORD", "")
        if len(password) < 12:
            raise CommandError("Set DEMO_USER_PASSWORD (>= 12 chars); `tasks init-env` does.")
        created = 0
        for username, role, camps in DEMO_USERS:
            user, is_new = User.objects.get_or_create(
                username=username, defaults={"role": role.value, "camps": camps}
            )
            if not is_new:
                continue
            user.set_password(password)
            if role is Role.ADMIN:
                user.is_staff = True
                user.save()
                user.user_permissions.set(
                    Permission.objects.filter(
                        content_type__app_label="accounts", codename__in=ADMIN_PERMISSIONS
                    )
                )
            else:
                user.save()
            created += 1
        self.stdout.write(f"demo users: {created} created, {len(DEMO_USERS) - created} existing")
