"""Web Kho permissions, layered over the existing internal identity contract."""

from access_audit.models import StaffActionGrant, StaffLocationGrant, StaffProfile, WarehouseAccess
from access_audit.policy import has_action_at_location as shared_action_at_location

from .models import StockLocation

CATALOG_READ = "inventory.catalog.read"
ADMINISTER = "inventory.access.manage"
VIEW_STOCK = "inventory.view_stock"
ADMIN = WarehouseAccess.Role.ADMIN
MANAGER = WarehouseAccess.Role.MANAGER
STAFF = WarehouseAccess.Role.STAFF

ACTION_GROUPS = {
    "Danh mục và quản trị": {
        CATALOG_READ: "Tra cứu danh mục",
        ADMINISTER: "Quản lý tài khoản và phân quyền Kho",
        "inventory.location_catalog.view": "Xem danh mục kho và cửa hàng",
        "inventory.location_catalog.create": "Tạo điểm tồn",
        "inventory.location_catalog.edit": "Sửa danh mục kho và cửa hàng",
        "inventory.location_catalog.status": "Đổi trạng thái điểm tồn",
        "inventory.location_catalog.map": "Gắn cửa hàng với điểm tồn",
    },
    "Tồn kho và nhận hàng": {
        VIEW_STOCK: "Xem tồn, lịch sử và dự báo",
        "inventory.receive": "Nhận hàng tại kho trung tâm",
        "inventory.delivery_return.receive": "Thực nhận hàng trả",
        "inventory.delivery_return.reconcile": "Đối soát hàng trả",
    },
    "Điều chuyển và kiểm kê": {
        "inventory.transfer.view": "Xem điều chuyển",
        "inventory.transfer.create": "Lập phiếu điều chuyển",
        "inventory.transfer.approve": "Duyệt điều chuyển",
        "inventory.transfer.dispatch": "Xuất điều chuyển",
        "inventory.transfer.receive": "Nhận điều chuyển",
        "inventory.transfer.resolve": "Đối soát điều chuyển",
        "inventory.transfer.configure": "Cấu hình kế hoạch điều chuyển",
        "inventory.stocktake.view": "Xem kiểm kê",
        "inventory.stocktake.create": "Lập phiếu kiểm kê",
        "inventory.stocktake.count": "Kiểm đếm và gửi phiếu",
        "inventory.stocktake.approve": "Duyệt kiểm kê",
    },
    "Mua hàng và bổ sung": {
        "inventory.replenishment.create": "Lập đề xuất bổ sung",
        "inventory.replenishment.review": "Xét duyệt đề xuất bổ sung",
        "inventory.purchase.create": "Quản lý nhà cung cấp và lập PO",
        "inventory.purchase.approve": "Duyệt PO",
        "inventory.purchase.send": "Gửi PO đã duyệt",
        "inventory.purchase-price.create": "Lập bảng giá nhà cung cấp",
        "inventory.purchase-price.approve": "Duyệt bảng giá",
    },
    "Kiểm tra chất lượng": {
        "inventory.qc.configure": "Cấu hình QC",
        "inventory.qc.check": "Kiểm tra và ghi bằng chứng QC",
        "inventory.qc.verify": "Xác minh lô hoặc hạn dùng",
        "inventory.qc.release": "Quyết định QC và giải phóng hàng",
        "inventory.discrepancy.record": "Ghi sai lệch nhận hàng",
        "inventory.discrepancy.resolve": "Xác nhận xử lý sai lệch",
        "inventory.qc.exception.approve": "Duyệt ngoại lệ hạn dùng",
    },
}
ALL_ACTIONS = {code for actions in ACTION_GROUPS.values() for code in actions}
ADMIN_ACTIONS = set(ACTION_GROUPS["Danh mục và quản trị"])
STAFF_ACTIONS = {
    CATALOG_READ, VIEW_STOCK, "inventory.receive", "inventory.delivery_return.receive",
    "inventory.transfer.view", "inventory.transfer.create", "inventory.transfer.dispatch",
    "inventory.transfer.receive", "inventory.stocktake.view", "inventory.stocktake.create",
    "inventory.stocktake.count", "inventory.discrepancy.record",
}
CHECKLIST = "inventory.qc.checklist"
SUGGEST_TRANSFER = "inventory.replenishment.transfer.prepare"
SUGGEST_PURCHASE = "inventory.replenishment.purchase.prepare"
EXTRA = {CHECKLIST, SUGGEST_TRANSFER, SUGGEST_PURCHASE}
ACTION_GROUPS["Thao tác nhân viên"] = {
    CHECKLIST: "Ghi checklist QC trên phần đang chờ",
    SUGGEST_TRANSFER: "Lập đề xuất điều chuyển theo tuyến",
    SUGGEST_PURCHASE: "Lập đề xuất mua bổ sung về trung tâm",
}
DEFAULT_ACTIONS = {
    ADMIN: ADMIN_ACTIONS,
    MANAGER: ALL_ACTIONS - {ADMINISTER},
    STAFF: STAFF_ACTIONS | EXTRA | {"inventory.purchase.create", "inventory.purchase-price.create"},
}
ROLE_ACTIONS = {**DEFAULT_ACTIONS, ADMIN: ADMIN_ACTIONS | {VIEW_STOCK}}
LEGACY_ROLES = {
    StaffProfile.ADMINISTRATION: ADMIN,
    StaffProfile.MANAGEMENT: MANAGER,
    StaffProfile.PURCHASING: MANAGER,
    StaffProfile.QUALITY_CONTROL: MANAGER,
    StaffProfile.POINT_OPERATIONS: STAFF,
}


def warehouse_access(user):
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return None
    return getattr(user, "warehouse_access", None)


def is_local_staff(user):
    access = warehouse_access(user)
    return bool(access and not access.legacy and access.role == STAFF)


def legacy_profiles(user):
    return set(user.staff_profile_grants.values_list("profile", flat=True))


def role_codes(user):
    access = warehouse_access(user)
    if access and not access.legacy:
        return [access.role] if access.enabled else []
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return []
    return sorted({LEGACY_ROLES[profile] for profile in legacy_profiles(user)})


def has_action(user, action, legacy_profile=None):
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return False
    access = warehouse_access(user)
    if access and not access.legacy:
        return access.enabled and action in ROLE_ACTIONS[access.role] and action in access.actions
    if action == ADMINISTER:
        return False  # Legacy administrators retain their separate administration endpoint.
    if action == CATALOG_READ:
        return bool(access and role_codes(user))
    grants = StaffActionGrant.objects.filter(profile_grant__user=user, action_code=action)
    if legacy_profile is not None:
        grants = grants.filter(profile_grant__profile=legacy_profile)
    return grants.exists()


def points_for(user):
    access = warehouse_access(user)
    if access and not access.legacy:
        if access.all_points:
            return StockLocation.objects.all()
        return StockLocation.objects.filter(warehouse_access_grants=access)
    return StockLocation.objects.filter(pk__in=StaffLocationGrant.objects.filter(user=user).values("location_id"))


def has_action_at_location(user, profile, action, location):
    access = warehouse_access(user)
    if not access or access.legacy:
        return shared_action_at_location(user, profile, action, location)
    return location is not None and has_action(user, action) and (
        access.all_points or access.points.filter(pk=location.pk).exists()
    )


def route_points(user, source, *, lock=False):
    from django.db.models import F
    from .models import DispatchRoute
    if not source or not source.is_active or not source.is_central or not is_local_staff(user):
        return StockLocation.objects.none()
    routes = DispatchRoute.objects.filter(user=user, source=source, store__stock_location=F("destination"),
                                          destination__is_central=False, destination__is_active=True)
    if lock:
        routes = routes.select_for_update(of=("self",)).order_by("pk")
    return StockLocation.objects.filter(pk__in=list(routes.values_list("destination_id", flat=True)))
