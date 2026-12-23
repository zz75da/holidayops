from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from holidayops_bo.accounts.views import LogoutView
from holidayops_bo.dashboard import views as dashboard

urlpatterns = [
    path("", dashboard.dashboard, name="dashboard"),
    path("tasks/<uuid:task_id>/advance", dashboard.advance_task, name="advance-task"),
    path("requests/", include("holidayops_bo.requests.urls")),
    path("healthz", dashboard.healthz, name="healthz"),
    path("login/", auth_views.LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    # Users change their own password (current + new password, policy validators).
    path(
        "password/change/",
        auth_views.PasswordChangeView.as_view(success_url="/password/change/done/"),
        name="password_change",
    ),
    path(
        "password/change/done/",
        auth_views.PasswordChangeDoneView.as_view(),
        name="password_change_done",
    ),
    path("admin/", admin.site.urls),
]
