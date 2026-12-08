"""Exact storage for signed changes and nonnegative stock quantities."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models

from sales.quantities import validate_positive_base_quantity


class SignedBaseQuantityField(models.DecimalField):
    def get_db_prep_save(self, value, connection):
        if value is not None:
            if not isinstance(value, Decimal) or not value.is_finite():
                raise ValidationError("Quantity must be a finite Decimal.")
            if value:
                validate_positive_base_quantity(abs(value))
        return super().get_db_prep_save(value, connection)
