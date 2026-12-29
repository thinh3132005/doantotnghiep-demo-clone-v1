from django.conf import settings
from django.db import models
from django.db.models import Q


class WarehouseAccess(models.Model):
    """Warehouse-only assignment. Legacy identity and grants remain available to other domains."""

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Quản trị"
        MANAGER = "MANAGER", "Quản lý kho"
        STAFF = "STAFF", "Nhân viên kho"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="warehouse_access",
    )
    role = models.CharField(max_length=12, choices=Role.choices)
    enabled = models.BooleanField(default=True)
    legacy = models.BooleanField(default=False)
    all_points = models.BooleanField(default=False)
    points = models.ManyToManyField("inventory.StockLocation", related_name="warehouse_access_grants", blank=True)
    actions = models.JSONField(default=list, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(role__in=("ADMIN", "MANAGER", "STAFF")),
                name="warehouse_access_known_role",
            ),
            models.CheckConstraint(
                condition=Q(all_points=False) | Q(role__in=("ADMIN", "MANAGER"), legacy=False),
                name="warehouse_scope_all_for_admin_manager",
            ),
        ]
