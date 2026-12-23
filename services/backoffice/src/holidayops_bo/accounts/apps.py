from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "holidayops_bo.accounts"
    label = "accounts"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        # Registers the failed-login counters (signal receivers).
        # Django apps must not import their models at module load; F401: imported for its
        # signal receivers only.
        from holidayops_bo.accounts import throttle  # noqa: F401, PLC0415
