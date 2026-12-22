"""User administration (django-unfold). Accounts can be deactivated, never deleted."""

from typing import Any

from django import forms
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.db.models import QuerySet
from django.http import HttpRequest
from unfold.admin import ModelAdmin
from unfold.forms import AdminPasswordChangeForm, UserChangeForm, UserCreationForm

from holidayops_bo.accounts.models import User
from holidayops_bo.ops.models import Camp


def camp_choices() -> list[tuple[str, str]]:
    return [(c.code, f"{c.code} - {c.name}") for c in Camp.objects.order_by("code")]


class CampsFormMixin(forms.ModelForm):  # type: ignore[type-arg]
    camps = forms.MultipleChoiceField(
        choices=camp_choices, required=False, widget=forms.CheckboxSelectMultiple
    )


class ResortUserChangeForm(CampsFormMixin, UserChangeForm):  # type: ignore[misc]
    pass


class ResortUserCreationForm(CampsFormMixin, UserCreationForm):  # type: ignore[misc]
    class Meta(UserCreationForm.Meta):  # type: ignore[misc]
        model = User
        fields = ("username", "role", "camps")


@admin.register(User)
class UserAdmin(BaseUserAdmin, ModelAdmin):  # type: ignore[type-arg,misc]
    form = ResortUserChangeForm
    add_form = ResortUserCreationForm
    change_password_form = AdminPasswordChangeForm
    list_display = ("username", "role", "camps", "is_active", "last_login")
    list_filter = ("role", "is_active")
    actions = ["deactivate", "reactivate"]
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Identity", {"fields": ("first_name", "last_name", "email")}),
        ("Access", {"fields": ("role", "camps", "is_active", "is_staff")}),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = ((None, {"fields": ("username", "role", "camps", "password1", "password2")}),)
    readonly_fields = ("last_login", "date_joined")

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def get_actions(self, request: HttpRequest, *args: Any, **kwargs: Any) -> dict[str, Any]:
        actions = super().get_actions(request, *args, **kwargs)
        actions.pop("delete_selected", None)
        return actions

    @admin.action(description="Deactivate selected accounts")
    def deactivate(self, request: HttpRequest, queryset: QuerySet[User]) -> None:
        count = queryset.exclude(username=request.user.get_username()).update(is_active=False)
        self.message_user(request, f"{count} account(s) deactivated.", messages.SUCCESS)

    @admin.action(description="Reactivate selected accounts")
    def reactivate(self, request: HttpRequest, queryset: QuerySet[User]) -> None:
        count = queryset.update(is_active=True)
        self.message_user(request, f"{count} account(s) reactivated.", messages.SUCCESS)
