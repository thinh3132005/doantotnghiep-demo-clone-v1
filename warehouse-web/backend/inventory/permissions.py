"""Action name for reading inventory at an assigned stock location."""

from access_audit.models import StaffProfile
from access_audit.policy import has_action_at_location as shared_action_at_location

from .warehouse_access import has_action, has_action_at_location


VIEW_STOCK_ACTION = "inventory.view_stock"
CREATE_PO_ACTION = "inventory.purchase.create"
APPROVE_PO_ACTION = "inventory.purchase.approve"
SEND_PO_ACTION = "inventory.purchase.send"
CREATE_SUPPLIER_PRICE_ACTION = "inventory.purchase-price.create"
APPROVE_SUPPLIER_PRICE_ACTION = "inventory.purchase-price.approve"


def has_chain_purchase_action(user, profile, action_code):
    """A chain purchase grant is independent of assigned stock locations."""
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return False
    allowed = {
        (StaffProfile.PURCHASING, CREATE_PO_ACTION),
        (StaffProfile.MANAGEMENT, APPROVE_PO_ACTION),
        (StaffProfile.PURCHASING, SEND_PO_ACTION),
        (StaffProfile.PURCHASING, CREATE_SUPPLIER_PRICE_ACTION),
        (StaffProfile.MANAGEMENT, APPROVE_SUPPLIER_PRICE_ACTION),
    }
    if (profile, action_code) not in allowed:
        return False
    return has_action(user, action_code, profile)


def can_view_shared_stock(user, location):
    return any(shared_action_at_location(user, profile, VIEW_STOCK_ACTION, location)
               for profile in StaffProfile.values)


def can_view_stock(user, location):
    return any(
        has_action_at_location(user, profile, VIEW_STOCK_ACTION, location)
        for profile in StaffProfile.values
    )
