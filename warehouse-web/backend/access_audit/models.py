from django.conf import settings
from django.db import models
from django.db.models import Q


class StaffProfile(models.TextChoices):
    ADMINISTRATION = "ADMINISTRATION", "Quản trị"
    MANAGEMENT = "MANAGEMENT", "Quản lý"
    PURCHASING = "PURCHASING", "Mua hàng"
    POINT_OPERATIONS = "POINT_OPERATIONS", "Vận hành tại điểm"
    QUALITY_CONTROL = "QUALITY_CONTROL", "Kiểm tra chất lượng (QC)"


class StaffProfileGrant(models.Model):
    """An internal account may hold several explicitly assigned profiles."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="staff_profile_grants",
    )
    profile = models.CharField(max_length=24, choices=StaffProfile.choices)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(profile__in=StaffProfile.values),
                name="staff_profile_known_value",
            ),
            models.UniqueConstraint(
                fields=["user", "profile"], name="staff_profile_user_unique"
            ),
        ]


class StaffLocationGrant(models.Model):
    """Location scope belongs to the account, independent of its profiles."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="staff_location_grants",
    )
    location = models.ForeignKey(
        "inventory.StockLocation",
        on_delete=models.PROTECT,
        related_name="staff_location_grants",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "location"], name="staff_location_user_unique"
            ),
        ]


class StaffActionGrant(models.Model):
    """An explicit action assigned to one account within one staff profile."""

    profile_grant = models.ForeignKey(
        StaffProfileGrant,
        on_delete=models.CASCADE,
        related_name="action_grants",
    )
    action_code = models.CharField(max_length=128)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(action_code__regex=r"^[^[:space:]]+$"),
                name="staff_action_code_no_whitespace",
            ),
            models.UniqueConstraint(
                fields=["profile_grant", "action_code"],
                name="staff_action_profile_code_unique",
            ),
        ]

    def save(self, *args, **kwargs):
        self.action_code = self.action_code.strip()
        super().save(*args, **kwargs)


class AuditEntryQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise TypeError("Audit entries are append-only")

    def delete(self):
        raise TypeError("Audit entries are append-only")

    def bulk_update(self, objs, fields, batch_size=None):
        raise TypeError("Audit entries are append-only")


class AuditEntry(models.Model):
    """Append-only trace for important changes across the three domains."""

    occurred_at = models.DateTimeField(auto_now_add=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="audit_entries_as_actor",
    )
    system_actor = models.CharField(max_length=128, blank=True, default="")
    action = models.CharField(max_length=128)
    target_kind = models.CharField(max_length=128)
    target_id = models.CharField(max_length=128)
    subject_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="audit_entries_as_subject",
    )
    location = models.ForeignKey(
        "inventory.StockLocation",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="audit_entries",
    )
    before_state = models.JSONField()
    after_state = models.JSONField()
    reason = models.TextField()
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="audit_entries_as_requester",
    )
    decision_maker = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="audit_entries_as_decision_maker",
    )

    objects = AuditEntryQuerySet.as_manager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(actor__isnull=False, system_actor="")
                    | (Q(actor__isnull=True) & ~Q(system_actor=""))
                ),
                name="audit_entry_one_actor",
            ),
            models.CheckConstraint(
                condition=Q(action__regex=r"[^[:space:]]"),
                name="audit_entry_action_nonempty",
            ),
            models.CheckConstraint(
                condition=Q(target_kind__regex=r"[^[:space:]]"),
                name="audit_entry_target_kind_nonempty",
            ),
            models.CheckConstraint(
                condition=Q(target_id__regex=r"[^[:space:]]"),
                name="audit_entry_target_id_nonempty",
            ),
            models.CheckConstraint(
                condition=Q(reason__regex=r"[^[:space:]]"),
                name="audit_entry_reason_nonempty",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise TypeError("Audit entries are append-only")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise TypeError("Audit entries are append-only")

from .warehouse_models import WarehouseAccess  # noqa: E402,F401
