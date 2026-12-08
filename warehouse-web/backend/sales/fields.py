"""Decimal storage guard for base-unit quantities."""

from django.db import models

from .quantities import validate_positive_base_quantity


class PositiveBaseQuantityField(models.DecimalField):
    """Prevent ORM writes from letting NUMERIC(18,6) round a quantity."""

    def get_db_prep_save(self, value, connection):
        if value is not None:
            validate_positive_base_quantity(value)
        return super().get_db_prep_save(value, connection)
