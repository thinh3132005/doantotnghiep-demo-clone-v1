"""Create repeatable, additive local data for the warehouse purchasing demo."""

from datetime import timedelta
from decimal import Decimal
import secrets

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from access_audit.models import (
    AuditEntry,
    StaffActionGrant,
    StaffLocationGrant,
    StaffProfile,
    StaffProfileGrant,
)
from access_audit.models import WarehouseAccess
from inventory.warehouse_access import LEGACY_ROLES
from inventory.models import (
    StockLocation,
    Store,
    Supplier,
    SupplierPriceVersion,
)
from inventory.permissions import (
    APPROVE_PO_ACTION,
    APPROVE_SUPPLIER_PRICE_ACTION,
    CREATE_PO_ACTION,
    CREATE_SUPPLIER_PRICE_ACTION,
    SEND_PO_ACTION,
    VIEW_STOCK_ACTION,
)
from inventory.receiving import RECEIVE_ACTION
from inventory.qc import (APPROVE_EXCEPTION, CHECK, CONFIGURE, RECORD_DISCREPANCY,
                          RELEASE, RESOLVE_DISCREPANCY, VERIFY)
from sales.models import Product, UnitOfMeasure


SYSTEM_ACTOR = "seed_warehouse_demo"
CENTRAL_CODE = "DEMO-CENTRAL"
STORE_LOCATION_CODE = "DEMO-POINT"
STORE_CODE = "DEMO-STORE"
UNIT_CODE = "DEMO-EA"
PRODUCT_SKU = "DEMO-SKU"
SUPPLIER_CODE = "NCC-DEMO-01"
PRICE_VERSION = "DEMO-PRICE-01"


class Command(BaseCommand):
    help = "Tạo dữ liệu demo mua hàng Kho trên cơ sở localhost, theo cách bổ sung và có thể chạy lại."

    def _write_output(self, message, style=None):
        stream = getattr(self.stdout, "_out", None)
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8")
            except (OSError, ValueError):
                pass
        self.stdout.write(style(message) if style else message)

    def _assert_local_development(self):
        if not settings.DEBUG:
            raise CommandError("Lệnh chỉ chạy khi DJANGO_DEBUG=1.")
        database = settings.DATABASES.get("default", {})
        host = (database.get("HOST") or "").strip().lower()
        if host not in {"localhost", "127.0.0.1", "::1"}:
            raise CommandError("Lệnh chỉ chạy với cơ sở dữ liệu đặt trên localhost.")

    @staticmethod
    def _audit(*, action, target_kind, target_id, reason, after_state, subject_user=None, location=None):
        AuditEntry.objects.create(
            actor=None,
            system_actor=SYSTEM_ACTOR,
            action=action,
            target_kind=target_kind,
            target_id=str(target_id),
            subject_user=subject_user,
            location=location,
            before_state={},
            after_state=after_state,
            reason=reason,
        )

    def _get_or_create_user(self, username, *, profiles, actions, location):
        user_model = get_user_model()
        user = user_model.objects.filter(username__iexact=username).first()
        password = None
        if user is None:
            password = secrets.token_urlsafe(18)
            user = user_model.objects.create_user(username=username, password=password)
            self._audit(
                action="inventory.demo_account.created",
                target_kind="auth_user",
                target_id=user.pk,
                subject_user=user,
                reason="Tạo tài khoản nội bộ cho dữ liệu demo mua hàng Kho.",
                after_state={"username": username},
            )
        elif user.username != username:
            raise CommandError(
                f"Đã tồn tại tài khoản gần trùng tên {username}; không tự ý đổi tài khoản hiện có."
            )
        elif not user.is_active or user.is_staff or user.is_superuser:
            raise CommandError(
                f"Tài khoản {username} không phải tài khoản demo hoạt động thông thường; lệnh dừng an toàn."
            )

        for profile in profiles:
            profile_grant, created = StaffProfileGrant.objects.get_or_create(
                user=user, profile=profile
            )
            if created:
                self._audit(
                    action="access.demo_profile_grant.created",
                    target_kind="staff_profile_grant",
                    target_id=profile_grant.pk,
                    subject_user=user,
                    reason="Gán hồ sơ tối thiểu cho tài khoản demo mua hàng Kho.",
                    after_state={"profile": profile},
                )
            for action_code in actions.get(profile, ()):
                action_grant, action_created = StaffActionGrant.objects.get_or_create(
                    profile_grant=profile_grant, action_code=action_code
                )
                if action_created:
                    self._audit(
                        action="access.demo_action_grant.created",
                        target_kind="staff_action_grant",
                        target_id=action_grant.pk,
                        subject_user=user,
                        reason="Gán quyền thao tác tối thiểu cho tài khoản demo mua hàng Kho.",
                        after_state={"profile": profile, "action_code": action_code},
                    )

        location_grant, location_created = StaffLocationGrant.objects.get_or_create(
            user=user, location=location
        )
        if location_created:
            self._audit(
                action="access.demo_location_grant.created",
                target_kind="staff_location_grant",
                target_id=location_grant.pk,
                subject_user=user,
                location=location,
                reason="Gán phạm vi điểm demo để xem tồn kho.",
                after_state={"location_code": location.code},
            )
        preferred_role = next((LEGACY_ROLES[value] for value in (
            StaffProfile.ADMINISTRATION, StaffProfile.MANAGEMENT, StaffProfile.PURCHASING,
            StaffProfile.QUALITY_CONTROL, StaffProfile.POINT_OPERATIONS,
        ) if value in profiles), None)
        if preferred_role:
            WarehouseAccess.objects.get_or_create(user=user, defaults={"role": preferred_role, "legacy": True})
        return user, password

    def _get_central_location(self):
        central = StockLocation.objects.filter(is_central=True).first()
        if central:
            if central.code.casefold() == CENTRAL_CODE.casefold() and not central.address.strip():
                central.address = "Địa chỉ demo: 01 Đường Kho, Phường Mẫu, Thành phố Hồ Chí Minh"
                central.save(update_fields=["address"])
                self._audit(
                    action="inventory.demo_location.address_configured",
                    target_kind="stock_location",
                    target_id=central.pk,
                    location=central,
                    reason="Bổ sung địa chỉ chỉ mẫu cho kho DEMO-CENTRAL để kiểm thử PDF trên localhost.",
                    after_state={"code": central.code, "address": central.address},
                )
            return central
        conflict = StockLocation.objects.filter(code__iexact=CENTRAL_CODE).first()
        if conflict:
            raise CommandError(
                f"Mã {CENTRAL_CODE} đã thuộc điểm tồn không phải kho trung tâm; không sửa bản ghi đó."
            )
        central = StockLocation.objects.create(
            code=CENTRAL_CODE,
            name="Kho trung tâm demo",
            address="Địa chỉ demo: 01 Đường Kho, Phường Mẫu, Thành phố Hồ Chí Minh",
            is_central=True,
        )
        self._audit(
            action="inventory.demo_location.created",
            target_kind="stock_location",
            target_id=central.pk,
            location=central,
            reason="Tạo kho trung tâm chỉ dùng cho dữ liệu demo localhost.",
            after_state={"code": central.code, "is_central": True, "address": central.address},
        )
        return central

    def _get_store_location(self):
        location = StockLocation.objects.filter(code__iexact=STORE_LOCATION_CODE).first()
        if location is None:
            location = StockLocation.objects.create(
                code=STORE_LOCATION_CODE,
                name="Điểm tồn cửa hàng demo",
            )
            self._audit(
                action="inventory.demo_location.created",
                target_kind="stock_location",
                target_id=location.pk,
                location=location,
                reason="Tạo điểm tồn cửa hàng chỉ dùng cho dữ liệu demo localhost.",
                after_state={"code": location.code, "is_central": False},
            )
        if location.is_central:
            raise CommandError(f"Mã {STORE_LOCATION_CODE} đang là kho trung tâm; không thể dùng làm điểm cửa hàng.")

        if not Store.objects.filter(stock_location=location).exists():
            store = Store.objects.filter(code__iexact=STORE_CODE).first()
            if store and store.stock_location_id != location.pk:
                raise CommandError(
                    f"Mã cửa hàng {STORE_CODE} đã ánh xạ sang điểm khác; lệnh không thay đổi ánh xạ hiện có."
                )
            if store is None:
                store = Store.objects.create(code=STORE_CODE, stock_location=location)
                self._audit(
                    action="inventory.demo_store.created",
                    target_kind="store",
                    target_id=store.pk,
                    location=location,
                    reason="Ánh xạ cửa hàng demo tới điểm tồn demo.",
                    after_state={"code": store.code, "stock_location_code": location.code},
                )
        return location

    def _get_product(self):
        product = Product.objects.filter(sku__iexact=PRODUCT_SKU).select_related("base_unit").first()
        if product:
            if product.quantity_step is None or product.quantity_step <= 0:
                raise CommandError(
                    f"SKU {PRODUCT_SKU} chưa có bước lượng hợp lệ; lệnh không sửa danh mục dùng chung."
                )
            return product

        unit = UnitOfMeasure.objects.filter(code__iexact=UNIT_CODE).first()
        if unit is None:
            unit = UnitOfMeasure.objects.create(code=UNIT_CODE, name="Cái demo")
            self._audit(
                action="inventory.demo_uom.created",
                target_kind="unit_of_measure",
                target_id=unit.pk,
                reason="Tạo đơn vị cơ sở demo vì danh mục dùng chung chưa có mã này.",
                after_state={"code": unit.code},
            )
        product = Product.objects.create(
            sku=PRODUCT_SKU,
            name="Sản phẩm demo",
            base_unit=unit,
            quantity_step=Decimal("1"),
        )
        self._audit(
            action="inventory.demo_product.created",
            target_kind="product",
            target_id=product.pk,
            reason="Tạo SKU dùng chung demo vì danh mục hiện chưa có mã này.",
            after_state={"sku": product.sku, "base_unit": unit.code, "quantity_step": "1"},
        )
        return product

    def _get_supplier(self, buyer):
        supplier = Supplier.objects.filter(code__iexact=SUPPLIER_CODE).first()
        if supplier:
            if not supplier.is_active:
                raise CommandError(
                    f"Nhà cung cấp demo {SUPPLIER_CODE} hiện không hoạt động; không tự ý kích hoạt lại."
                )
            return supplier
        supplier = Supplier.objects.create(
            code=SUPPLIER_CODE,
            name="Nhà cung cấp mẫu An Phát",
            contact_name="Bộ phận bán hàng demo",
            email="demo-supplier@example.invalid",
            phone="0900000000",
            address="Địa chỉ mẫu chỉ dùng trong môi trường localhost",
            is_active=True,
        )
        self._audit(
            action="inventory.supplier.created",
            target_kind="supplier",
            target_id=supplier.pk,
            subject_user=buyer,
            reason="Tạo nhà cung cấp mẫu cho luồng demo mua hàng.",
            after_state={"code": supplier.code, "name": supplier.name, "is_active": True},
        )
        return supplier

    def _get_price(self, *, buyer, supplier, product):
        price = SupplierPriceVersion.objects.filter(
            supplier=supplier, product=product, version=PRICE_VERSION
        ).first()
        if price:
            return price
        today = timezone.localdate()
        price = SupplierPriceVersion.objects.create(
            supplier=supplier,
            product=product,
            version=PRICE_VERSION,
            unit_price=Decimal("10000.000000"),
            valid_from=today,
            valid_to=today + timedelta(days=90),
            status=SupplierPriceVersion.Status.DRAFT,
            created_by=buyer,
        )
        self._audit(
            action="inventory.supplier_price.created",
            target_kind="supplier_price_version",
            target_id=price.pk,
            subject_user=buyer,
            reason="Tạo bảng giá demo ở trạng thái nháp để người dùng kiểm tra quy trình.",
            after_state={
                "supplier_code": supplier.code,
                "sku": product.sku,
                "version": price.version,
                "status": price.status,
                "unit_price": f"{price.unit_price:.6f}",
                "valid_from": price.valid_from.isoformat(),
                "valid_to": price.valid_to.isoformat(),
            },
        )
        return price

    def handle(self, *args, **options):
        self._assert_local_development()
        with transaction.atomic():
            central = self._get_central_location()
            store_location = self._get_store_location()
            buyer, buyer_password = self._get_or_create_user(
                "demo-preview",
                profiles=(StaffProfile.POINT_OPERATIONS, StaffProfile.PURCHASING),
                actions={
                    StaffProfile.POINT_OPERATIONS: (VIEW_STOCK_ACTION,),
                    StaffProfile.PURCHASING: (CREATE_PO_ACTION, CREATE_SUPPLIER_PRICE_ACTION, SEND_PO_ACTION),
                },
                location=store_location,
            )
            approver, approver_password = self._get_or_create_user(
                "demo-kho",
                profiles=(StaffProfile.POINT_OPERATIONS, StaffProfile.MANAGEMENT),
                actions={
                    StaffProfile.POINT_OPERATIONS: (VIEW_STOCK_ACTION,),
                    StaffProfile.MANAGEMENT: (APPROVE_PO_ACTION, APPROVE_SUPPLIER_PRICE_ACTION),
                },
                location=store_location,
            )
            receiver, receiver_password = self._get_or_create_user(
                "demo-nhan-kho",
                profiles=(StaffProfile.POINT_OPERATIONS,),
                actions={StaffProfile.POINT_OPERATIONS: (VIEW_STOCK_ACTION, RECEIVE_ACTION)},
                location=central,
            )
            qc_warehouse, qc_warehouse_password = self._get_or_create_user(
                "demo-qc-warehouse",
                profiles=(StaffProfile.POINT_OPERATIONS,),
                actions={StaffProfile.POINT_OPERATIONS: (RECORD_DISCREPANCY,)},
                location=central,
            )
            qc_staff, qc_password = self._get_or_create_user(
                "demo-qc",
                profiles=(StaffProfile.QUALITY_CONTROL,),
                actions={StaffProfile.QUALITY_CONTROL: (CHECK, RELEASE, VERIFY)},
                location=central,
            )
            qc_manager, qc_manager_password = self._get_or_create_user(
                "demo-qc-manager",
                profiles=(StaffProfile.MANAGEMENT,),
                actions={StaffProfile.MANAGEMENT: (CONFIGURE, RESOLVE_DISCREPANCY, APPROVE_EXCEPTION)},
                location=central,
            )
            product = self._get_product()
            supplier = self._get_supplier(buyer)
            price = self._get_price(buyer=buyer, supplier=supplier, product=product)

        self._write_output(
            "Dữ liệu demo mua hàng Kho đã sẵn sàng trên localhost.", self.style.SUCCESS
        )
        self._write_output(f"Kho trung tâm: {central.code}; điểm cửa hàng: {store_location.code}")
        self._write_output(
            f"Nhà cung cấp: {supplier.code}; SKU: {product.sku}; phiên bản giá: {price.version} ({price.status})"
        )
        self._write_output(
            "Người lập: demo-preview; người duyệt: demo-kho; "
            "người nhận kho trung tâm: demo-nhan-kho; "
            "sai lệch: demo-qc-warehouse; QC: demo-qc; quản lý QC: demo-qc-manager; "
            "không thay đổi mật khẩu tài khoản đã tồn tại."
        )
        if buyer_password:
            self._write_output(
                f"Mật khẩu mới của demo-preview (chỉ hiện lần này): {buyer_password}",
                self.style.WARNING,
            )
        if approver_password:
            self._write_output(
                f"Mật khẩu mới của demo-kho (chỉ hiện lần này): {approver_password}",
                self.style.WARNING,
            )
        if receiver_password:
            self._write_output(
                f"Mật khẩu mới của demo-nhan-kho (chỉ hiện lần này): {receiver_password}",
                self.style.WARNING,
            )
        if qc_password:
            self._write_output(f"Mật khẩu mới của demo-qc (chỉ hiện lần này): {qc_password}", self.style.WARNING)
        if qc_warehouse_password:
            self._write_output(f"Mật khẩu mới của demo-qc-warehouse (chỉ hiện lần này): {qc_warehouse_password}", self.style.WARNING)
        if qc_manager_password:
            self._write_output(f"Mật khẩu mới của demo-qc-manager (chỉ hiện lần này): {qc_manager_password}", self.style.WARNING)
        if price.status != SupplierPriceVersion.Status.DRAFT:
            self._write_output(
                "Phiên bản demo đã có trạng thái khác bản nháp nên được giữ nguyên; hãy tạo mã phiên bản mới trên giao diện để chạy lại vòng đời."
            )
