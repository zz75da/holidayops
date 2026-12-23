from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from holidayops_bo.dashboard import views as dashboard

urlpatterns = [
    path("", dashboard.dashboard, name="dashboard"),
    path("tasks/<uuid:task_id>/advance", dashboard.advance_task, name="advance-task"),
    path("requests/", include("holidayops_bo.requests.urls")),
    path("healthz", dashboard.healthz, name="healthz"),
    path("login/", auth_views.LoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("admin/", admin.site.urls),
]
