"""Login throttling: too many failed logins for one username from one address lock it out.

Done in the authentication backend, so every login form (back-office and admin) is covered.
After ``MAX_FAILURES`` failures within ``WINDOW_SECONDS`` for the same (username, client
address), further attempts are refused without checking the password, until the window
expires. The answer is the usual "invalid login" message: it does not tell an attacker
whether the password was right. Counters live in the Django cache (per process with the
default local-memory cache, which is enough for this single-process deployment; a shared
cache would be needed behind several workers).
"""

import hashlib
from typing import TYPE_CHECKING, Any

from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.base_user import AbstractBaseUser
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.dispatch import receiver
from django.http import HttpRequest

if TYPE_CHECKING:  # the stubs' alias for the configured user model (no runtime name)
    from django.contrib.auth.models import _User

MAX_FAILURES = 5
WINDOW_SECONDS = 15 * 60


def _key(username: str | None, request: HttpRequest | None) -> str:
    address = request.META.get("REMOTE_ADDR", "") if request is not None else ""
    raw = f"{(username or '').strip().lower()}|{address}"
    # Hashed: the cache never holds usernames or addresses in clear.
    return "login-fail:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def is_locked(username: str | None, request: HttpRequest | None) -> bool:
    return int(cache.get(_key(username, request), 0)) >= MAX_FAILURES


class ThrottledModelBackend(ModelBackend):
    def authenticate(
        self,
        request: HttpRequest | None,
        username: str | None = None,
        password: str | None = None,
        **kwargs: Any,
    ) -> "_User | None":
        if is_locked(username, request):
            raise PermissionDenied("too many failed logins")  # stops the backend chain
        return super().authenticate(request, username=username, password=password, **kwargs)


@receiver(user_login_failed)
def _count_failure(sender: Any, credentials: dict[str, Any], request: HttpRequest | None = None,
                   **kwargs: Any) -> None:  # fmt: skip
    key = _key(credentials.get("username"), request)
    if cache.add(key, 1, WINDOW_SECONDS):
        return
    try:
        cache.incr(key)
    except ValueError:  # expired between add and incr
        cache.set(key, 1, WINDOW_SECONDS)


@receiver(user_logged_in)
def _reset(sender: Any, request: HttpRequest | None, user: AbstractBaseUser, **kwargs: Any) -> None:
    cache.delete(_key(user.get_username(), request))
