"""Account views: logout that also clears the browser's copy of the session's data."""

from typing import Any

from django.contrib.auth import views as auth_views
from django.http import HttpRequest, HttpResponse

# ASVS 5.0 V14.3.1: authenticated data is cleared from client storage when the session ends.
CLEAR_SITE_DATA = '"cache", "cookies", "storage"'


class LogoutView(auth_views.LogoutView):
    """Django's POST-only logout, plus a ``Clear-Site-Data`` header."""

    def post(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        response = super().post(request, *args, **kwargs)
        response["Clear-Site-Data"] = CLEAR_SITE_DATA
        return response
