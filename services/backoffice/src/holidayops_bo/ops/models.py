"""Read-only views of business tables owned by FastAPI/Alembic (managed = False).

Every business write goes through the API (holidayops_bo.api_client). These models refuse
save() and delete(). Health tables and raw emails are absent on purpose: the
`backoffice_app` database role has no SELECT on them.
"""

from typing import Any

from django.db import models


class ReadOnlyModel(models.Model):
    class Meta:
        abstract = True
        managed = False

    def save(self, *args: Any, **kwargs: Any) -> None:
        raise PermissionError("Business data is written through the HolidayOps API only.")

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise PermissionError("Business data is written through the HolidayOps API only.")


class Camp(ReadOnlyModel):
    id = models.UUIDField(primary_key=True)
    code = models.CharField(max_length=8)
    name = models.CharField(max_length=120)
    region = models.CharField(max_length=60)
    status = models.CharField(max_length=32)

    class Meta(ReadOnlyModel.Meta):
        db_table = 'ops"."camp'

    def __str__(self) -> str:
        return f"{self.code} {self.name}"


class Client(ReadOnlyModel):
    id = models.UUIDField(primary_key=True)
    full_name = models.CharField(max_length=160)
    country = models.CharField(max_length=2, null=True)

    class Meta(ReadOnlyModel.Meta):
        db_table = 'ops"."client'


class Request(ReadOnlyModel):
    id = models.UUIDField(primary_key=True)
    camp = models.ForeignKey(Camp, on_delete=models.DO_NOTHING, null=True, db_column="camp_id")
    category = models.CharField(max_length=32)
    status = models.CharField(max_length=32)
    min_confidence = models.DecimalField(max_digits=4, decimal_places=3, null=True)
    model = models.CharField(max_length=80, null=True)
    reviewed_by = models.CharField(max_length=150, null=True)
    reviewed_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField()

    class Meta(ReadOnlyModel.Meta):
        db_table = 'ops"."request'


class Dossier(ReadOnlyModel):
    id = models.UUIDField(primary_key=True)
    reference = models.CharField(max_length=20)
    client = models.ForeignKey(Client, on_delete=models.DO_NOTHING, db_column="client_id")
    status = models.CharField(max_length=32)
    travel_start = models.DateField()
    travel_end = models.DateField()
    adults = models.SmallIntegerField()
    children = models.SmallIntegerField()

    class Meta(ReadOnlyModel.Meta):
        db_table = 'ops"."dossier'


class DossierSegment(ReadOnlyModel):
    id = models.UUIDField(primary_key=True)
    dossier = models.ForeignKey(
        Dossier, on_delete=models.DO_NOTHING, db_column="dossier_id", related_name="segments"
    )
    kind = models.CharField(max_length=32)
    camp = models.ForeignKey(Camp, on_delete=models.DO_NOTHING, null=True, db_column="camp_id")
    start_date = models.DateField()
    end_date = models.DateField()

    class Meta(ReadOnlyModel.Meta):
        db_table = 'ops"."dossier_segment'


class ServiceTask(ReadOnlyModel):
    id = models.UUIDField(primary_key=True)
    camp = models.ForeignKey(Camp, on_delete=models.DO_NOTHING, db_column="camp_id")
    dossier = models.ForeignKey(
        Dossier, on_delete=models.DO_NOTHING, null=True, db_column="dossier_id"
    )
    department = models.CharField(max_length=32)
    title = models.CharField(max_length=200)
    priority = models.CharField(max_length=32)
    status = models.CharField(max_length=32)
    contains_health_ref = models.BooleanField()
    due_date = models.DateField(null=True)
    assignee = models.CharField(max_length=150, null=True)

    class Meta(ReadOnlyModel.Meta):
        db_table = 'ops"."service_task'
