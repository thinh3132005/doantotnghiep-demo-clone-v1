"""Registration requires a pinned Warehouse target and one designated manager."""
from django.conf import settings
from django.db import connection

from .warehouse_access import CATALOG_READ, MANAGER, warehouse_access

REGISTER = "inventory.catalog.register"


def enabled():
    target = getattr(settings, "WAREHOUSE_REGISTRATION_TARGET", ())
    cfg = connection.settings_dict
    return bool(connection.vendor == "postgresql" and connection.alias == "default"
                and target and all(target) and getattr(settings, "WAREHOUSE_REGISTRAR", "")
                and tuple(cfg[k] for k in ("HOST", "PORT", "NAME", "USER")) == target)


def eligible(user):
    access = warehouse_access(user)
    return bool(enabled() and access and not access.legacy and access.enabled and access.role == MANAGER
                and user.username == settings.WAREHOUSE_REGISTRAR and CATALOG_READ in access.actions)


def allowed(user):
    return eligible(user) and REGISTER in user.warehouse_access.actions
