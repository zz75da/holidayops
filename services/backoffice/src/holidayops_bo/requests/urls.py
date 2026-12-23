from django.urls import path

from holidayops_bo.requests import views

app_name = "requests"
urlpatterns = [
    path("", views.request_list, name="list"),
    path("<uuid:request_id>/", views.request_detail, name="detail"),
    path(
        "<uuid:request_id>/<str:action>",
        views.request_action,
        name="action",
    ),
]
