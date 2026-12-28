from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import F, Q
from django.db.models.functions import Lower

from .fields import SignedBaseQuantityField
from .qc_storage import PrivateQCStorage


class StockLocation(models.Model):
    """Inventory-owned location code shared across the three domains (D-07)."""

    code = models.CharField(max_length=128)
    name = models.CharField(max_length=255)
    address = models.TextField(blank=True, default="")
    contact_name = models.CharField(max_length=255, blank=True, default="")
    contact_phone = models.CharField(max_length=64, blank=True, default="")
    area_sqm = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    is_central = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(code__regex=r"^[^[:space:]](.*[^[:space:]])?$"),
                name="inventory_location_code_trimmed_nonempty",
            ),
            models.CheckConstraint(
                condition=Q(name__regex=r"[^[:space:]]"),
                name="inventory_location_name_nonempty",
            ),
            models.UniqueConstraint(Lower("code"), name="inventory_location_code_ci_unique"),
            models.CheckConstraint(
                condition=Q(area_sqm__isnull=True) | Q(area_sqm__gt=0),
                name="inventory_location_area_positive",
            ),
            models.CheckConstraint(
                condition=Q(is_central=False) | Q(is_active=True),
                name="inventory_central_location_active",
            ),
            models.UniqueConstraint(
                fields=["is_central"],
                condition=Q(is_central=True),
                name="inventory_single_central_location",
            ),
        ]

    def save(self, *args, **kwargs):
        self.code = self.code.strip()
        self.name = self.name.strip()
        self.address = self.address.strip()
        if self.is_central and self.pk is not None:
            with transaction.atomic():
                StockLocation.objects.select_for_update().get(pk=self.pk)
                if Store.objects.filter(stock_location_id=self.pk).exists():
                    raise ValidationError("A store stock location cannot be the central warehouse.")
                return super().save(*args, **kwargs)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.code} - {self.name}"


class Store(models.Model):
    """Inventory-owned store code mapped to one stock location."""

    code = models.CharField(max_length=128)
    stock_location = models.OneToOneField(
        StockLocation, on_delete=models.PROTECT, related_name="store"
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(code__regex=r"^[^[:space:]](.*[^[:space:]])?$"),
                name="inventory_store_code_trimmed_nonempty",
            ),
            models.UniqueConstraint(Lower("code"), name="inventory_store_code_ci_unique"),
        ]

    def save(self, *args, **kwargs):
        self.code = self.code.strip()
        if self.stock_location_id is not None:
            with transaction.atomic():
                location = StockLocation.objects.select_for_update().get(pk=self.stock_location_id)
                if location.is_central:
                    raise ValidationError("The central warehouse cannot be mapped to a store.")
                if not location.is_active and (
                    not self.pk or not Store.objects.filter(pk=self.pk, stock_location_id=location.pk).exists()
                ):
                    raise ValidationError("Không ánh xạ cửa hàng vào điểm tồn ngừng hoạt động.")
                return super().save(*args, **kwargs)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.code} -> {self.stock_location.code}"


class StoreProfile(models.Model):
    """Optional Warehouse directory data, independent of the stock point."""
    store = models.OneToOneField(Store, primary_key=True, on_delete=models.CASCADE, related_name="profile")
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=4000, blank=True)
    contact_name = models.CharField(max_length=255, blank=True)
    contact_phone = models.CharField(max_length=64, blank=True)


class StockLot(models.Model):
    """One internal lot identity for one recorded receipt, independent of supplier codes."""

    product = models.ForeignKey(
        "sales.Product", on_delete=models.PROTECT, related_name="stock_lots"
    )
    receipt_line_ref = models.CharField(max_length=128)
    supplier_lot_code = models.CharField(max_length=128, blank=True)
    expires_on = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(receipt_line_ref__regex=r"^[^[:space:]](.*[^[:space:]])?$"),
                name="inventory_lot_receipt_ref_nonempty",
            ),
        ]

    def save(self, *args, **kwargs):
        self.receipt_line_ref = self.receipt_line_ref.strip()
        self.supplier_lot_code = self.supplier_lot_code.strip()
        super().save(*args, **kwargs)


class StockPosition(models.Model):
    """Current physical, held and quarantined quantities at one point and lot."""

    location = models.ForeignKey(StockLocation, on_delete=models.PROTECT)
    lot = models.ForeignKey(StockLot, on_delete=models.PROTECT)
    physical = SignedBaseQuantityField(max_digits=18, decimal_places=6, default=Decimal("0"))
    reserved = SignedBaseQuantityField(max_digits=18, decimal_places=6, default=Decimal("0"))
    quarantined = SignedBaseQuantityField(max_digits=18, decimal_places=6, default=Decimal("0"))

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["location", "lot"], name="inventory_position_location_lot_unique"
            ),
            models.CheckConstraint(
                condition=Q(physical__gte=0, reserved__gte=0, quarantined__gte=0),
                name="inventory_position_nonnegative",
            ),
            models.CheckConstraint(
                condition=Q(physical__gte=F("reserved") + F("quarantined")),
                name="inventory_position_allocations_within_physical",
            ),
        ]

    @property
    def available(self):
        return self.physical - self.reserved - self.quarantined


class StockLedgerEntryQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise TypeError("Stock ledger entries are append-only")

    def delete(self):
        raise TypeError("Stock ledger entries are append-only")

    def bulk_update(self, objs, fields, batch_size=None):
        raise TypeError("Stock ledger entries are append-only")


class StockLedgerEntry(models.Model):
    """Immutable record of one stock position change through the inventory service."""

    occurred_at = models.DateTimeField(auto_now_add=True)
    location = models.ForeignKey(StockLocation, on_delete=models.PROTECT)
    lot = models.ForeignKey(StockLot, on_delete=models.PROTECT)
    physical_delta = SignedBaseQuantityField(max_digits=18, decimal_places=6, default=Decimal("0"))
    reserved_delta = SignedBaseQuantityField(max_digits=18, decimal_places=6, default=Decimal("0"))
    quarantined_delta = SignedBaseQuantityField(max_digits=18, decimal_places=6, default=Decimal("0"))
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT
    )
    system_actor = models.CharField(max_length=128, blank=True, default="")
    reason = models.TextField()
    reference = models.CharField(max_length=128)

    objects = StockLedgerEntryQuerySet.as_manager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(actor__isnull=False, system_actor="")
                    | (Q(actor__isnull=True) & ~Q(system_actor=""))
                ),
                name="inventory_ledger_one_actor",
            ),
            models.CheckConstraint(
                condition=(
                    ~Q(physical_delta=0)
                    | ~Q(reserved_delta=0)
                    | ~Q(quarantined_delta=0)
                ),
                name="inventory_ledger_nonzero_delta",
            ),
            models.CheckConstraint(
                condition=Q(reason__regex=r"[^[:space:]]"),
                name="inventory_ledger_reason_nonempty",
            ),
            models.CheckConstraint(
                condition=Q(reference__regex=r"[^[:space:]]"),
                name="inventory_ledger_reference_nonempty",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise TypeError("Stock ledger entries are append-only")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise TypeError("Stock ledger entries are append-only")


class InventoryCommandResult(models.Model):
    """Committed result for one idempotent command from another domain."""

    source = models.CharField(max_length=64)
    event_id = models.CharField(max_length=128)
    operation = models.CharField(max_length=64)
    payload_hash = models.CharField(max_length=64)
    result = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["source", "event_id"], name="inventory_command_source_event_unique"
            ),
        ]


class StockReservation(models.Model):
    """One cart held at one store's mapped stock location."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Đang giữ"
        RELEASED = "RELEASED", "Đã giải phóng"
        HANDED_OVER = "HANDED_OVER", "Đã bàn giao"

    request = models.OneToOneField(
        InventoryCommandResult, on_delete=models.PROTECT, related_name="reservation"
    )
    order_ref = models.CharField(max_length=128, unique=True)
    store = models.ForeignKey(Store, on_delete=models.PROTECT)
    location = models.ForeignKey(StockLocation, on_delete=models.PROTECT)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    held_at = models.DateTimeField()
    expires_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(expires_at__gt=F("held_at")),
                name="inventory_reservation_expiry_after_hold",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["ACTIVE", "RELEASED", "HANDED_OVER"]),
                name="inventory_reservation_status_known",
            ),
        ]


class StockReservationLine(models.Model):
    reservation = models.ForeignKey(
        StockReservation, on_delete=models.PROTECT, related_name="lines"
    )
    order_line_ref = models.CharField(max_length=128)
    product = models.ForeignKey("sales.Product", on_delete=models.PROTECT)
    quantity = SignedBaseQuantityField(max_digits=18, decimal_places=6)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["reservation", "order_line_ref"],
                name="inventory_reservation_line_unique",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gt=0), name="inventory_reservation_line_positive"
            ),
        ]


class StockReservationAllocation(models.Model):
    line = models.ForeignKey(
        StockReservationLine, on_delete=models.PROTECT, related_name="allocations"
    )
    lot = models.ForeignKey(StockLot, on_delete=models.PROTECT)
    quantity = SignedBaseQuantityField(max_digits=18, decimal_places=6)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["line", "lot"], name="inventory_reservation_allocation_unique"
            ),
            models.CheckConstraint(
                condition=Q(quantity__gt=0), name="inventory_reservation_allocation_positive"
            ),
        ]


class Supplier(models.Model):
    """Inventory-owned supplier identity and optional contact details."""

    code = models.CharField(max_length=128)
    name = models.CharField(max_length=255)
    contact_name = models.CharField(max_length=255, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    phone = models.CharField(max_length=64, blank=True, default="")
    address = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("code"), name="inventory_supplier_code_ci_unique"),
            models.CheckConstraint(condition=Q(code__regex=r"^[^[:space:]](.*[^[:space:]])?$"), name="inventory_supplier_code_nonempty"),
            models.CheckConstraint(condition=Q(name__regex=r"[^[:space:]]"), name="inventory_supplier_name_nonempty"),
        ]

    def save(self, *args, **kwargs):
        self.code = self.code.strip()
        self.name = self.name.strip()
        self.contact_name = self.contact_name.strip()
        self.email = self.email.strip().lower()
        self.phone = self.phone.strip()
        self.address = self.address.strip()
        super().save(*args, **kwargs)


class SupplierPriceVersion(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Bản nháp"
        SUBMITTED = "SUBMITTED", "Chờ duyệt"
        APPROVED = "APPROVED", "Đã duyệt"
        REJECTED = "REJECTED", "Đã từ chối"

    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT)
    product = models.ForeignKey("sales.Product", on_delete=models.PROTECT)
    version = models.CharField(max_length=128)
    unit_price = models.DecimalField(max_digits=18, decimal_places=6)
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="created_supplier_price_versions",
    )
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="submitted_supplier_price_versions",
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="approved_supplier_price_versions",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="rejected_supplier_price_versions",
    )
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["supplier", "product", "version"], name="inventory_price_version_unique"),
            models.CheckConstraint(condition=Q(unit_price__gt=0), name="inventory_price_positive"),
            models.CheckConstraint(condition=Q(valid_to__isnull=True) | Q(valid_to__gte=F("valid_from")), name="inventory_price_valid_dates"),
            models.CheckConstraint(
                condition=Q(status__in=("DRAFT", "SUBMITTED", "APPROVED", "REJECTED")),
                name="inventory_price_known_status",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status="DRAFT", submitted_by__isnull=True, submitted_at__isnull=True,
                      approved_by__isnull=True, approved_at__isnull=True,
                      rejected_by__isnull=True, rejected_at__isnull=True, rejection_reason="")
                    | Q(status="SUBMITTED", submitted_by__isnull=False,
                        submitted_at__isnull=False, approved_by__isnull=True, approved_at__isnull=True,
                        rejected_by__isnull=True, rejected_at__isnull=True, rejection_reason="")
                    | (
                        Q(status="APPROVED", approved_by__isnull=False, approved_at__isnull=False,
                          rejected_by__isnull=True, rejected_at__isnull=True, rejection_reason="")
                        & (
                            Q(submitted_by__isnull=True, submitted_at__isnull=True)
                            | Q(submitted_by__isnull=False, submitted_at__isnull=False)
                        )
                    )
                    | Q(status="REJECTED", submitted_by__isnull=False, submitted_at__isnull=False,
                        approved_by__isnull=True, approved_at__isnull=True,
                        rejected_by__isnull=False, rejected_at__isnull=False)
                    & ~Q(rejection_reason="")
                ),
                name="inventory_price_status_consistent",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status="APPROVED", created_by__isnull=True, created_at__isnull=True)
                    | Q(created_by__isnull=False, created_at__isnull=False)
                ),
                name="inventory_price_creator_metadata_consistent",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            original = SupplierPriceVersion.objects.get(pk=self.pk)
            if original.status != self.Status.DRAFT or self.status != self.Status.DRAFT:
                raise ValidationError("Only draft supplier price versions can be edited.")
        self.version = self.version.strip()
        if not self.version:
            raise ValidationError("A price version is required.")
        super().save(*args, **kwargs)


class PurchaseOrder(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Chờ duyệt"
        APPROVED = "APPROVED", "Đã duyệt"

    code = models.CharField(max_length=128)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT)
    destination = models.ForeignKey(StockLocation, on_delete=models.PROTECT)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    requested_delivery_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_purchase_orders")
    created_at = models.DateTimeField(auto_now_add=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="approved_purchase_orders")
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("code"), name="inventory_po_code_ci_unique"),
            models.CheckConstraint(condition=Q(code__regex=r"^[^[:space:]](.*[^[:space:]])?$"), name="inventory_po_code_nonempty"),
            models.CheckConstraint(condition=Q(status__in=("DRAFT", "APPROVED")), name="inventory_po_known_status"),
            models.CheckConstraint(condition=Q(status="DRAFT", approved_by__isnull=True, approved_at__isnull=True) | Q(status="APPROVED", approved_by__isnull=False, approved_at__isnull=False), name="inventory_po_approval_consistent"),
        ]

    def save(self, *args, **kwargs):
        self.code = self.code.strip()
        if self.pk is not None:
            original = PurchaseOrder.objects.get(pk=self.pk)
            if original.status == self.Status.APPROVED:
                raise ValidationError("Approved purchase orders cannot be changed.")
        super().save(*args, **kwargs)


class PurchaseOrderLine(models.Model):
    order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="lines")
    product = models.ForeignKey("sales.Product", on_delete=models.PROTECT)
    purchase_proposal = models.ForeignKey(
        "inventory.ReplenishmentProposal", on_delete=models.PROTECT, null=True, blank=True,
        related_name="purchase_order_lines",
    )
    quantity = SignedBaseQuantityField(max_digits=18, decimal_places=6)
    price_version = models.ForeignKey(SupplierPriceVersion, on_delete=models.PROTECT)
    unit_price = models.DecimalField(max_digits=18, decimal_places=6)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["order", "product"], name="inventory_po_product_unique"),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="inventory_po_quantity_positive"),
            models.CheckConstraint(condition=Q(unit_price__gt=0), name="inventory_po_line_price_positive"),
        ]

    def save(self, *args, **kwargs):
        if self.order.status == PurchaseOrder.Status.APPROVED or self.pk is not None:
            raise ValidationError("Purchase order lines cannot be changed after creation.")
        super().save(*args, **kwargs)


class PurchaseOrderClosure(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Chờ quyết định"
        APPROVED = "APPROVED", "Đã đóng"
        REJECTED = "REJECTED", "Đã từ chối"

    order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="closure_requests")
    request_event = models.CharField(max_length=128)
    evidence_reference = models.CharField(max_length=128)
    request_reason = models.TextField()
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="requested_po_closures")
    requested_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    decision_event = models.CharField(max_length=128, null=True)
    decision_reason = models.TextField(blank=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="decided_po_closures")
    decided_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["order", "request_event"], name="inventory_po_closure_request_event"),
            models.UniqueConstraint(fields=["order", "decision_event"], name="inventory_po_closure_decision_event"),
            models.UniqueConstraint(fields=["order"], condition=Q(status__in=("PENDING", "APPROVED")),
                                    name="inventory_po_closure_active_unique"),
            models.CheckConstraint(condition=(
                Q(status="PENDING", decision_event__isnull=True, decided_by__isnull=True, decided_at__isnull=True)
                | (Q(status__in=("APPROVED", "REJECTED"), decision_event__isnull=False, decided_by__isnull=False,
                     decided_at__isnull=False) & ~Q(decided_by=F("requested_by")))
            ), name="inventory_po_closure_decision_valid"),
        ]


class PurchaseOrderClosedLine(models.Model):
    closure = models.ForeignKey(PurchaseOrderClosure, on_delete=models.PROTECT, related_name="closed_lines")
    order_line = models.OneToOneField(PurchaseOrderLine, on_delete=models.PROTECT, related_name="closed_remainder")
    quantity = SignedBaseQuantityField(max_digits=18, decimal_places=6)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(quantity__gt=0), name="inventory_po_closed_qty_positive")]


class PurchaseReceipt(models.Model):
    """One posted delivery against an approved PO at the central warehouse."""

    code = models.CharField(max_length=128)
    order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="receipts")
    supplier_document_number = models.CharField(max_length=128)
    supplier_document_date = models.DateField()
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="purchase_receipts"
    )
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("code"), name="inventory_receipt_code_ci_unique"),
            models.CheckConstraint(
                condition=Q(code__regex=r"^[^[:space:]](.*[^[:space:]])?$"),
                name="inventory_receipt_code_nonempty",
            ),
            models.CheckConstraint(
                condition=Q(supplier_document_number__regex=r"^[^[:space:]](.*[^[:space:]])?$"),
                name="inventory_receipt_document_nonempty",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValidationError("Posted purchase receipts cannot be changed.")
        self.code = self.code.strip()
        self.supplier_document_number = self.supplier_document_number.strip()
        super().save(*args, **kwargs)


class PurchaseReceiptLine(models.Model):
    receipt = models.ForeignKey(PurchaseReceipt, on_delete=models.PROTECT, related_name="lines")
    order_line = models.ForeignKey(PurchaseOrderLine, on_delete=models.PROTECT, related_name="receipt_lines")
    document_quantity = SignedBaseQuantityField(max_digits=18, decimal_places=6)
    received_quantity = SignedBaseQuantityField(max_digits=18, decimal_places=6)
    lot = models.OneToOneField(
        StockLot, null=True, blank=True, on_delete=models.PROTECT, related_name="purchase_receipt_line"
    )
    # Receipt-time observations remain unchanged when QC later verifies lot data.
    original_supplier_lot_code = models.CharField(max_length=128, blank=True, default="")
    original_expires_on = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(document_quantity__gte=0, received_quantity__gte=0),
                name="inventory_receipt_line_quantities_nonnegative",
            ),
            models.CheckConstraint(
                condition=Q(received_quantity=0, lot__isnull=True)
                | Q(received_quantity__gt=0, lot__isnull=False),
                name="inventory_receipt_line_lot_consistent",
            ),
        ]

    @property
    def discrepancy(self):
        return self.received_quantity - self.document_quantity

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValidationError("Posted purchase receipt lines cannot be changed.")
        super().save(*args, **kwargs)


class ExpiryAlertPolicy(models.Model):
    """Append-only alert thresholds; independent from inbound QC acceptance."""

    product = models.ForeignKey("sales.Product", null=True, blank=True, on_delete=models.PROTECT)
    group_code = models.CharField(max_length=128, blank=True, default="")
    warning_days = models.PositiveIntegerField()
    urgent_days = models.PositiveIntegerField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(Q(product__isnull=False, group_code="") | (Q(product__isnull=True) & ~Q(group_code=""))),
                name="inventory_expiry_alert_one_scope",
            ),
            models.CheckConstraint(condition=Q(urgent_days__gt=0) & Q(warning_days__gt=F("urgent_days")),
                                   name="inventory_expiry_alert_threshold_order"),
        ]


class QCPolicyVersion(models.Model):
    """Inventory-owned, versioned QC rule for a Sales SKU or canonical Sales group."""

    class ExpiryMode(models.TextChoices):
        REQUIRED = "REQUIRED", "Có hạn dùng"
        NOT_APPLICABLE = "NOT_APPLICABLE", "Không áp dụng hạn dùng"

    product = models.ForeignKey("sales.Product", null=True, blank=True, on_delete=models.PROTECT)
    group_code = models.CharField(max_length=128, blank=True, default="")
    version = models.PositiveIntegerField()
    effective_from = models.DateField()
    effective_until = models.DateField(null=True, blank=True)
    expiry_mode = models.CharField(max_length=20, choices=ExpiryMode.choices)
    min_remaining_days = models.PositiveIntegerField(null=True, blank=True)
    na_allowed = models.JSONField(default=list)
    required_document_types = models.JSONField(default=list)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(Q(product__isnull=False, group_code="") | (Q(product__isnull=True) & ~Q(group_code=""))),
                name="inventory_qc_policy_one_scope",
            ),
            models.CheckConstraint(
                condition=(Q(expiry_mode="REQUIRED", min_remaining_days__isnull=False)
                           | Q(expiry_mode="NOT_APPLICABLE", min_remaining_days__isnull=True)),
                name="inventory_qc_policy_expiry_consistent",
            ),
            models.CheckConstraint(
                condition=Q(effective_until__isnull=True) | Q(effective_until__gte=F("effective_from")),
                name="inventory_qc_policy_dates_ordered",
            ),
        ]


class QCEvidenceSettings(models.Model):
    """Optional values intentionally have no business defaults; missing values block release."""

    max_file_bytes = models.PositiveIntegerField(null=True, blank=True)
    retention_days = models.PositiveIntegerField(null=True, blank=True)
    business_timezone = models.CharField(max_length=64, blank=True, default="")
    document_retention_days = models.JSONField(default=dict)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    changed_at = models.DateTimeField(auto_now=True)


class QCPart(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Chờ QC"
        RELEASED = "RELEASED", "Đã giải phóng"
        REJECTED = "REJECTED", "Không đạt"

    lot = models.ForeignKey(StockLot, on_delete=models.PROTECT, related_name="qc_parts")
    quantity = SignedBaseQuantityField(max_digits=18, decimal_places=6)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(quantity__gt=0), name="inventory_qc_part_positive")]


class QCCheckResult(models.Model):
    class Result(models.TextChoices):
        PASS = "PASS", "Đạt"
        FAIL = "FAIL", "Không đạt"
        NA = "NA", "Không áp dụng"

    part = models.ForeignKey(QCPart, on_delete=models.PROTECT, related_name="checks")
    criterion = models.CharField(max_length=32)
    result = models.CharField(max_length=4, choices=Result.choices)
    note = models.TextField(blank=True, default="")
    checked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    checked_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["part", "criterion"], name="inventory_qc_check_part_criterion_unique")]


class QCDiscrepancy(models.Model):
    class Kind(models.TextChoices):
        SHORTAGE = "SHORTAGE", "Thiếu"
        EXCESS = "EXCESS", "Thừa"
        WRONG_SKU = "WRONG_SKU", "Sai SKU"
        DOCUMENT = "DOCUMENT", "Chứng từ"
        IDENTITY = "IDENTITY", "Nhận diện lô"
        EXPIRY = "EXPIRY", "Hạn dùng"
        QUALITY = "QUALITY", "Chất lượng"

    order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="qc_discrepancies")
    receipt = models.ForeignKey(PurchaseReceipt, null=True, blank=True, on_delete=models.PROTECT, related_name="qc_discrepancies")
    lot = models.ForeignKey(StockLot, null=True, blank=True, on_delete=models.PROTECT)
    part = models.ForeignKey(QCPart, null=True, blank=True, on_delete=models.PROTECT,
                             related_name="discrepancies")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    observed_sku = models.CharField(max_length=128, blank=True, default="")
    quantity = SignedBaseQuantityField(max_digits=18, decimal_places=6, null=True, blank=True)
    quantity_unit = models.CharField(max_length=64, blank=True, default="")
    holding_location = models.CharField(max_length=255)
    description = models.TextField()
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="qc_discrepancies_recorded")
    recorded_at = models.DateTimeField(auto_now_add=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="qc_discrepancies_resolved")
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution = models.TextField(blank=True, default="")

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(quantity__isnull=True) | Q(quantity__gt=0), name="inventory_qc_discrepancy_quantity_positive"),
            models.CheckConstraint(condition=Q(part__isnull=True) | Q(kind="QUALITY", lot__isnull=False), name="inventory_qc_part_discrepancy_quality"),
        ]


class QCEvidence(models.Model):
    order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT)
    receipt = models.ForeignKey(PurchaseReceipt, null=True, blank=True, on_delete=models.PROTECT)
    lot = models.ForeignKey(StockLot, null=True, blank=True, on_delete=models.PROTECT)
    part = models.ForeignKey(QCPart, null=True, blank=True, on_delete=models.PROTECT)
    discrepancy = models.ForeignKey(QCDiscrepancy, null=True, blank=True, on_delete=models.PROTECT)
    purpose = models.CharField(max_length=32)
    file = models.FileField(storage=PrivateQCStorage(), upload_to="qc/%Y/%m/%d")
    original_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=32)
    size_bytes = models.PositiveIntegerField()
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    retention_hold = models.BooleanField(default=False)
    retention_reason = models.TextField(blank=True, default="")
    retain_until = models.DateTimeField(null=True, blank=True)


class QCLotVerification(models.Model):
    lot = models.ForeignKey(StockLot, on_delete=models.PROTECT, related_name="qc_verifications")
    proposed_lot_code = models.CharField(max_length=128, blank=True, default="")
    proposed_expires_on = models.DateField(null=True, blank=True)
    evidence = models.ForeignKey(QCEvidence, on_delete=models.PROTECT)
    reason = models.TextField()
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="qc_verifications_requested")
    requested_at = models.DateTimeField(auto_now_add=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="qc_verifications_verified")
    verified_at = models.DateTimeField(null=True, blank=True)
    accepted = models.BooleanField(null=True, blank=True)


class QCExpiryException(models.Model):
    part = models.ForeignKey(QCPart, on_delete=models.PROTECT, related_name="expiry_exceptions")
    policy = models.ForeignKey(QCPolicyVersion, on_delete=models.PROTECT)
    effective_expires_on = models.DateField()
    minimum_days = models.PositiveIntegerField()
    remaining_days = models.IntegerField()
    reason = models.TextField()
    evidence = models.ForeignKey(QCEvidence, on_delete=models.PROTECT)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="qc_exceptions_requested")
    requested_at = models.DateTimeField(auto_now_add=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="qc_exceptions_decided")
    decided_at = models.DateTimeField(null=True, blank=True)
    approved = models.BooleanField(null=True, blank=True)
    decision_reason = models.TextField(blank=True, default="")


class QCDecision(models.Model):
    class Outcome(models.TextChoices):
        RELEASE = "RELEASE", "Giải phóng"
        REJECT = "REJECT", "Không đạt"

    part = models.OneToOneField(QCPart, on_delete=models.PROTECT, related_name="decision")
    outcome = models.CharField(max_length=8, choices=Outcome.choices)
    policy = models.ForeignKey(QCPolicyVersion, on_delete=models.PROTECT)
    policy_snapshot = models.JSONField()
    reason = models.TextField()
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    decided_at = models.DateTimeField(auto_now_add=True)


class PurchaseOrderSendAttempt(models.Model):
    class Status(models.TextChoices):
        SENDING = "SENDING", "Đang gửi"
        SENT = "SENT", "Đã gửi"
        FAILED = "FAILED", "Gửi thất bại"
        UNKNOWN = "UNKNOWN", "Chưa xác định kết quả"

    order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="send_attempts")
    attempt_number = models.PositiveIntegerField()
    sent_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="purchase_order_send_attempts"
    )
    recipient_email = models.EmailField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.SENDING)
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    failure_detail = models.TextField(blank=True, default="")
    message_id = models.CharField(max_length=255, blank=True, default="")
    pdf_sha256 = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        ordering = ["attempt_number"]
        constraints = [
            models.UniqueConstraint(fields=["order", "attempt_number"], name="inventory_po_send_attempt_number_unique"),
            models.UniqueConstraint(
                fields=["order"], condition=Q(status="SENDING"), name="inventory_po_one_active_send"
            ),
            models.CheckConstraint(
                condition=Q(status__in=("SENDING", "SENT", "FAILED", "UNKNOWN")),
                name="inventory_po_send_known_status",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status="SENDING", completed_at__isnull=True, failure_detail="")
                    | Q(status="SENT", completed_at__isnull=False, failure_detail="")
                    | Q(status__in=("FAILED", "UNKNOWN"), completed_at__isnull=False)
                    & ~Q(failure_detail="")
                ),
                name="inventory_po_send_status_consistent",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            original = PurchaseOrderSendAttempt.objects.get(pk=self.pk)
            immutable_fields = ("order_id", "attempt_number", "sent_by_id", "recipient_email", "started_at")
            if any(getattr(original, field) != getattr(self, field) for field in immutable_fields):
                raise ValidationError("Thông tin cố định của lần gửi PO không được thay đổi.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise TypeError("Purchase order send attempts are retained for audit")


class PurchaseOrderSupplierResponse(models.Model):
    order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="supplier_responses")
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="purchase_order_supplier_responses"
    )
    response_text = models.TextField()
    expected_delivery_date = models.DateField(null=True, blank=True)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-recorded_at", "-id"]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise TypeError("Supplier responses are append-only")
        self.response_text = self.response_text.strip()
        if not self.response_text:
            raise ValidationError("Phản hồi nhà cung cấp không được để trống.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise TypeError("Supplier responses are append-only")

# Transfer models are registered in this app without changing the Sales catalogue.
from .transfer_models import (TransferSourcePlan, StockTransfer, TransferLine, TransferAllocation,
                              TransferReceipt, TransferReceiptLine, TransferIssue)  # noqa: E402,F401

from .stocktake_models import Stocktake, StocktakeLine, StocktakeObservation  # noqa: E402,F401
from .delivery_return_models import (DeliveryReturn, DeliveryReturnLine, DeliveryReturnReceiptLine,
                                     DeliveryReturnDiscrepancy)  # noqa: E402,F401
from .demand_forecast_models import DemandForecastRun, DemandForecastSeries  # noqa: E402,F401
from .replenishment_models import (  # noqa: E402,F401
    PurchaseReplenishmentPolicy, ReplenishmentProposal, ReplenishmentProposalDestination,
    ReplenishmentTransferDraft, StoreReplenishmentPolicy,
)


class QCPartRevision(models.Model):
    """Append-only lineage. Only a shortage request has a subsequent decision."""
    part = models.ForeignKey(QCPart, on_delete=models.PROTECT, related_name="revisions")
    line = models.ForeignKey(PurchaseReceiptLine, on_delete=models.PROTECT)
    kind = models.CharField(max_length=10, choices=[("SHORTAGE", "Thiếu"), ("SPLIT", "Tách")])
    quantity = SignedBaseQuantityField(max_digits=18, decimal_places=6)
    evidence = models.OneToOneField(QCEvidence, null=True, on_delete=models.PROTECT)
    discrepancy = models.OneToOneField(QCDiscrepancy, null=True, on_delete=models.PROTECT)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    requested_at = models.DateTimeField(auto_now_add=True)
    reason = models.TextField()
    approved = models.BooleanField(null=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+")
    decided_at = models.DateTimeField(null=True)
    resolution = models.TextField(blank=True)
    first = models.OneToOneField(QCPart, null=True, on_delete=models.PROTECT, related_name="+")
    second = models.OneToOneField(QCPart, null=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["part"], condition=Q(approved=True) | Q(approved__isnull=True),
                                    name="qc_one_live_revision"),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="qc_revision_positive"),
            models.CheckConstraint(condition=~Q(decided_by=F("requested_by")), name="qc_revision_independent"),
            models.CheckConstraint(condition=(
                Q(kind="SHORTAGE", evidence__isnull=False, discrepancy__isnull=False, second__isnull=True)
                | Q(kind="SPLIT", evidence__isnull=True, discrepancy__isnull=True, approved=True,
                    first__isnull=False, second__isnull=False)
            ), name="qc_revision_shape"),
        ]


class DispatchRoute(models.Model):
    """Permission to nominate a destination only. Never grants destination access."""
    user = models.ForeignKey("auth.User", on_delete=models.CASCADE)
    source = models.ForeignKey(StockLocation, related_name="+", on_delete=models.CASCADE)
    store = models.ForeignKey(Store, related_name="+", on_delete=models.CASCADE)
    destination = models.ForeignKey(StockLocation, related_name="+", on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("user", "source", "destination"), name="unique_dispatch_route")]
