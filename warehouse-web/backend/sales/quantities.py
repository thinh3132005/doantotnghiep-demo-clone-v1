"""Base-unit quantity rules shared by Sales and Inventory (design 13)."""

from decimal import Decimal

from django.core.exceptions import ValidationError


def validate_positive_base_quantity(value: Decimal) -> Decimal:
    """Reject values PostgreSQL NUMERIC(18,6) would round or cannot hold."""
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValidationError("Quantity must be a finite Decimal.", code="invalid_quantity")
    if value <= 0:
        raise ValidationError("Quantity must be positive.", code="nonpositive_quantity")
    if value.as_tuple().exponent < -6 or value.adjusted() >= 12:
        raise ValidationError(
            "Quantity must fit NUMERIC(18,6) exactly.", code="quantity_precision"
        )
    return value


def validate_sku_quantity(product, quantity: Decimal) -> Decimal:
    """Validate a base-unit amount against its Sales-owned SKU step."""
    validate_positive_base_quantity(quantity)
    step = product.quantity_step
    if step is None:
        raise ValidationError(
            "SKU quantity step is not configured.", code="quantity_step_missing"
        )
    validate_positive_base_quantity(step)
    if quantity % step != 0:
        raise ValidationError(
            "Quantity is not a multiple of the SKU step.", code="quantity_step"
        )
    return quantity
