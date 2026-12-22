"""Template context shared by every page: the operator's names from ``domain.json``."""

from django.http import HttpRequest

from holidayops_core.domain.config import current


def brand(request: HttpRequest) -> dict[str, str]:
    op = current().operator
    return {"brand_product": op.product, "brand_operator": op.name}
