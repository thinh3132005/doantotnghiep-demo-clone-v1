"""Warehouse-specific account provisioning and permission management."""

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db.models import F
from django.db import IntegrityError, transaction
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from access_audit.models import AuditEntry, StaffProfile, WarehouseAccess

from .location_catalog import read_text
from .models import StockLocation, DispatchRoute
from . import registration_policy as registration
from .warehouse_access import (
    ACTION_GROUPS, ADMIN, ADMIN_ACTIONS, ADMINISTER, ALL_ACTIONS, CATALOG_READ, DEFAULT_ACTIONS, MANAGER,
    ROLE_ACTIONS, STAFF, STAFF_ACTIONS, VIEW_STOCK, has_action, points_for, role_codes,
)

PURCHASING = {"inventory.purchase.create", "inventory.purchase.send", "inventory.purchase-price.create"}
QC = {"inventory.qc.check", "inventory.qc.release", "inventory.qc.verify"}
OPS = STAFF_ACTIONS - {CATALOG_READ, VIEW_STOCK} | {"inventory.replenishment.create"}
MANAGEMENT = ALL_ACTIONS - PURCHASING - QC - OPS - {ADMINISTER, CATALOG_READ}
MANAGEMENT |= {"inventory.replenishment.create", "inventory.transfer.view", "inventory.stocktake.view"}
LEGACY_ACTIONS = {
    StaffProfile.ADMINISTRATION: ADMIN_ACTIONS - {ADMINISTER, CATALOG_READ} | {VIEW_STOCK},
    StaffProfile.MANAGEMENT: MANAGEMENT,
    StaffProfile.PURCHASING: PURCHASING | {VIEW_STOCK},
    StaffProfile.QUALITY_CONTROL: QC | {VIEW_STOCK},
    StaffProfile.POINT_OPERATIONS: OPS | {VIEW_STOCK},
}


def assignment_payload(user):
    access = getattr(user, "warehouse_access", None)
    roles = role_codes(user)
    if access and not access.legacy:
        return {
            "routes": sorted(DispatchRoute.objects.filter(user=user, source__is_active=True, source__is_central=True,
                                                       destination__is_active=True, store__stock_location_id=F("destination_id"))
                             .values_list("destination__code", flat=True)),
            "role": access.role, "roles": [access.role], "all_points": access.all_points,
            "points": [] if access.all_points else list(access.points.order_by("code").values_list("code", flat=True)),
            "actions": sorted(access.actions), "legacy": False, "enabled": user.is_active and access.enabled,
        }
    actions = {
        action for profile in user.staff_profile_grants.all().prefetch_related("action_grants")
        for action in profile.action_grants.values_list("action_code", flat=True) if action in LEGACY_ACTIONS[profile.profile]
    }
    if has_action(user, ADMINISTER):
        actions.add(ADMINISTER)
    if has_action(user, CATALOG_READ):
        actions.add(CATALOG_READ)
    return {
        "role": next((role for role in (ADMIN, MANAGER, STAFF) if role in roles), STAFF), "roles": roles,
        "all_points": False, "points": list(points_for(user).order_by("code").values_list("code", flat=True)),
        "actions": sorted(actions), "legacy": True, "enabled": user.is_active,
    }


def account_payload(user):
    return {"id": user.pk, "username": user.get_username(), "full_name": user.get_full_name(), **assignment_payload(user)}


def _allowed(role):
    if role == MANAGER and registration.enabled():
        return ROLE_ACTIONS[role] | {registration.REGISTER}
    return ROLE_ACTIONS[role]


def _assignment(data):
    role = data.get("role")
    if not isinstance(role, str) or role not in ROLE_ACTIONS:
        raise ValidationError("Chọn một hồ sơ quyền Kho hợp lệ.")
    all_points = data.get("all_points", role in {ADMIN, MANAGER})
    enabled = data.get("enabled", True)
    if type(all_points) is not bool or type(enabled) is not bool or (all_points and role == STAFF):
        raise ValidationError("Phạm vi hoặc trạng thái tài khoản Kho không hợp lệ.")
    codes = data.get("points", [])
    if not isinstance(codes, list) or any(not isinstance(code, str) for code in codes):
        raise ValidationError("Danh sách điểm phụ trách không hợp lệ.")
    points = StockLocation.objects.filter(code__in=codes)
    if (all_points and codes) or points.count() != len(set(codes)):
        raise ValidationError("Điểm phụ trách không hợp lệ với phạm vi đã chọn.")
    actions = data.get("actions", sorted(DEFAULT_ACTIONS[role]))
    if not isinstance(actions, list) or any(not isinstance(action, str) or action not in _allowed(role)
                                           for action in actions):
        raise ValidationError("Có quyền thao tác không phù hợp với hồ sơ đã chọn.")
    return {"role": role, "all_points": all_points, "actions": sorted(set(actions)), "enabled": enabled,
            "legacy": False}, points


class WarehouseAccessView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not has_action(request.user, ADMINISTER):
            return Response({"detail": "Chỉ Quản trị được quản lý quyền Kho."}, status=403)
        username = request.query_params.get("username", "").strip()
        subject = get_user_model().objects.filter(username__iexact=username, warehouse_access__legacy=False).order_by("pk").first()
        if username and subject is None:
            return Response({"detail": "Không tìm thấy tài khoản."}, status=404)
        return Response({
            "subject": {**account_payload(subject),
                        "registration_eligible": registration.eligible(subject)} if subject else None,
            "roles": [{"code": role, "label": label, "defaults": sorted(DEFAULT_ACTIONS[role]),
                       "allowed": sorted(_allowed(role))} for role, label in WarehouseAccess.Role.choices],
            "groups": {**ACTION_GROUPS, "Đăng ký tại Kho": {
                registration.REGISTER: "Đăng ký SKU và đơn vị cơ sở",
            }} if registration.enabled() else ACTION_GROUPS,
            "route_options": list(StockLocation.objects.filter(is_active=True, is_central=False, store__isnull=False)
                                  .order_by("code").values("code", "name")),
            "central": StockLocation.objects.filter(is_central=True, is_active=True).values_list("code", flat=True).first(),
            "points": list(StockLocation.objects.order_by("code").values("code", "name")),
        }, headers={"Cache-Control": "no-store"})

    def post(self, request):
        return self._write(request, create=True)

    def put(self, request):
        return self._write(request, create=False)

    def _write(self, request, *, create):
        if not has_action(request.user, ADMINISTER):
            return Response({"detail": "Chỉ Quản trị được quản lý quyền Kho."}, status=403)
        users = get_user_model()
        try:
            if not isinstance(request.data, dict):
                raise ValidationError("Dữ liệu không hợp lệ.")
            data = request.data
            if not create and not {"all_points", "points", "actions", "enabled"}.issubset(data):
                raise ValidationError("Cần chọn rõ phạm vi, quyền thao tác và trạng thái khi cập nhật.")
            username = read_text(data, "username", 150)
            reason = "Tạo tài khoản Kho." if create else read_text(data, "reason", 2000)
            candidate = None if create else users.objects.filter(username=username, warehouse_access__legacy=False).first()
            if not create and candidate is None:
                return Response({"detail": "Không tìm thấy tài khoản."}, status=404)
            ids = [request.user.pk] if create else [request.user.pk, candidate.pk]
            with transaction.atomic():
                locked_users = {user.pk: user for user in users.objects.select_for_update().filter(pk__in=ids).order_by("pk")}
                locked = locked_users[request.user.pk]
                if not has_action(locked, ADMINISTER):
                    return Response({"detail": "Quyền quản trị Kho đã thay đổi."}, status=403)
                defaults, points = _assignment(data)
                eligible = candidate and registration.eligible(locked_users[candidate.pk])
                if registration.REGISTER in defaults["actions"] and (
                    not eligible or CATALOG_READ not in defaults["actions"]
                ):
                    raise ValidationError("Chỉ cấp quyền đăng ký cho Quản lý kho được chỉ định.")
                if (candidate and not eligible
                        and registration.REGISTER in locked_users[candidate.pk].warehouse_access.actions):
                    if defaults["role"] != MANAGER or CATALOG_READ not in defaults["actions"]:
                        raise ValidationError("Cần rà quyền đăng ký danh mục trước khi đổi vai trò.")
                    defaults["actions"] = sorted(set(defaults["actions"]) | {registration.REGISTER})
                if create:
                    username = username.lower()
                    if users.objects.filter(username__iexact=username).exists():
                        return Response({"detail": "Tên đăng nhập đã tồn tại."}, status=409)
                    name = read_text(data, "full_name", 150)
                    password = data.get("password")
                    if not isinstance(password, str) or not password or len(password) > 256:
                        raise ValidationError("Cần mật khẩu hợp lệ.")
                    user = users(username=username, first_name=name)
                    users._meta.get_field("username").clean(username, user)
                    validate_password(password, user)
                    user.set_password(password)
                    user.save()
                    before = {}
                else:
                    user = locked_users.get(candidate.pk)
                    if user is None:
                        return Response({"detail": "Không tìm thấy tài khoản."}, status=404)
                    if user.pk == request.user.pk:
                        return Response({"detail": "Quản trị khác phải thay đổi phân quyền của bạn."}, status=403)
                    before = account_payload(user)
                    if before["legacy"] and data.get("replace_legacy") is not True:
                        raise ValidationError("Xác nhận chuyển từ quyền cũ sang hồ sơ Kho.")
                access, _ = WarehouseAccess.objects.update_or_create(user=user, defaults=defaults)
                access.points.set(points)
                if "routes" in data or access.role != STAFF or not points.filter(is_central=True).exists():
                    codes = data.get("routes", [])
                    if (not isinstance(codes, list) or any(not isinstance(code, str) for code in codes)
                            or len(set(codes)) != len(codes)):
                        raise ValidationError("Danh sách tuyến không hợp lệ.")
                    source = points.filter(is_central=True, is_active=True).first()
                    targets = list(StockLocation.objects.select_related("store").filter(
                        is_active=True, is_central=False, store__isnull=False, code__in=codes))
                    if codes and (access.role != STAFF or not source or len(targets) != len(codes)):
                        raise ValidationError("Chỉ cấp tuyến từ trung tâm cho nhân viên phụ trách nguồn.")
                    DispatchRoute.objects.filter(user=user).delete()
                    DispatchRoute.objects.bulk_create([
                        DispatchRoute(user=user, source=source, store=t.store, destination=t) for t in targets])
                user.refresh_from_db()
                after = account_payload(user)
                if before != after:
                    AuditEntry.objects.create(
                        actor=locked, action="inventory.access.created" if create else "inventory.access.updated",
                        target_kind="warehouse_access", target_id=str(user.pk), subject_user=user,
                        before_state=before, after_state=after, reason=reason,
                    )
            return Response({**after, "registration_eligible": registration.eligible(user)},
                            status=201 if create else 200, headers={"Cache-Control": "no-store"})
        except ValidationError as error:
            return Response({"detail": " ".join(error.messages)}, status=400)
        except IntegrityError:
            if create and users.objects.filter(username__iexact=username).exists():
                return Response({"detail": "Tên đăng nhập đã tồn tại."}, status=409)
            raise
