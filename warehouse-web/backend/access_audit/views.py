"""Administrator-only access grant API for existing internal accounts."""

from django.contrib.auth import get_user_model
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from inventory.transfer_permissions import ACTIONS as TRANSFER_ACTIONS
from inventory.delivery_return_permissions import ACTIONS as DELIVERY_RETURN_ACTIONS
from inventory.stocktake_permissions import ACTIONS as STOCKTAKE_ACTIONS, LABELS as STOCKTAKE_LABELS
from inventory.models import StockLocation
from inventory.replenishment_proposals import CREATE as CREATE_REPLENISHMENT, REVIEW as REVIEW_REPLENISHMENT
from inventory.location_catalog import (
    CREATE as CREATE_LOCATION_CATALOG,
    EDIT as EDIT_LOCATION_CATALOG,
    MAP as MAP_LOCATION_CATALOG,
    PROFILES as LOCATION_CATALOG_PROFILES,
    STATUS as STATUS_LOCATION_CATALOG,
    VIEW as VIEW_LOCATION_CATALOG,
)
from inventory.permissions import (
    APPROVE_PO_ACTION,
    APPROVE_SUPPLIER_PRICE_ACTION,
    CREATE_PO_ACTION,
    SEND_PO_ACTION,
    CREATE_SUPPLIER_PRICE_ACTION,
    VIEW_STOCK_ACTION,
)

from .models import StaffLocationGrant, StaffProfile, StaffProfileGrant
from .services import (
    grant_action,
    grant_location,
    grant_profile,
    revoke_action,
    revoke_location,
    revoke_profile,
)


def _subject_payload(subject):
    profiles = StaffProfileGrant.objects.filter(user=subject).order_by("profile").prefetch_related(
        "action_grants"
    )
    locations = StaffLocationGrant.objects.filter(user=subject).select_related(
        "location"
    ).order_by("location__code")
    return {
        "username": subject.get_username(),
        "active": subject.is_active,
        "profiles": [
            {
                "code": grant.profile,
                "label": StaffProfile(grant.profile).label,
                "actions": sorted(action.action_code for action in grant.action_grants.all()),
            }
            for grant in profiles
        ],
        "locations": [
            {"code": grant.location.code, "name": grant.location.name}
            for grant in locations
        ],
    }


def _response_payload(subject):
    return {
        "subject": _subject_payload(subject),
        "options": {
            "profiles": [{"code": code, "label": label} for code, label in StaffProfile.choices],
            "actions": [{"code": code, "label": label} for code, (_, label) in DELIVERY_RETURN_ACTIONS.items()] + [{"code": code, "label": STOCKTAKE_LABELS[name]} for name, (code, profiles) in STOCKTAKE_ACTIONS.items()] + [{"code": code, "label": "Điều chuyển: " + name} for name, (code, profiles) in TRANSFER_ACTIONS.items()] + [
                {"code": VIEW_STOCK_ACTION, "label": "Xem tồn kho"},
                {"code": CREATE_REPLENISHMENT, "label": "Lập hồ sơ đề xuất bổ sung"},
                {"code": REVIEW_REPLENISHMENT, "label": "Quyết định đề xuất bổ sung (hồ sơ Quản lý)"},
                {"code": CREATE_PO_ACTION, "label": "Lập PO cấp chuỗi (hồ sơ Mua hàng)"},
                {"code": APPROVE_PO_ACTION, "label": "Duyệt PO cấp chuỗi (hồ sơ Quản lý)"},
                {"code": SEND_PO_ACTION, "label": "Gửi PO nhà cung cấp (hồ sơ Mua hàng)"},
                {"code": CREATE_SUPPLIER_PRICE_ACTION, "label": "Lập bảng giá nhà cung cấp (hồ sơ Mua hàng)"},
                {"code": APPROVE_SUPPLIER_PRICE_ACTION, "label": "Duyệt bảng giá cấp chuỗi (hồ sơ Quản lý)"},
                {"code": VIEW_LOCATION_CATALOG, "label": "Danh mục Kho/Điểm tồn: Xem (Quản trị/Quản lý)"},
                {"code": CREATE_LOCATION_CATALOG, "label": "Danh mục Kho/Điểm tồn: Tạo điểm tồn (Quản trị/Quản lý)"},
                {"code": EDIT_LOCATION_CATALOG, "label": "Danh mục Kho/Điểm tồn: Sửa thông tin (Quản trị/Quản lý)"},
                {"code": STATUS_LOCATION_CATALOG, "label": "Danh mục Kho/Điểm tồn: Đổi trạng thái (Quản trị/Quản lý)"},
                {"code": MAP_LOCATION_CATALOG, "label": "Danh mục Cửa hàng: Gán / đổi ánh xạ điểm tồn (Quản trị/Quản lý)"},
            ],
            "locations": list(
                StockLocation.objects.order_by("code").values("code", "name")
            ),
        },
    }


class AdminAccessView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def _administrator(self, request):
        return request.user.is_active and StaffProfileGrant.objects.filter(
            user=request.user, profile=StaffProfile.ADMINISTRATION
        ).exists()

    def _subject(self, username):
        if not isinstance(username, str) or not username.strip():
            return None
        return get_user_model()._default_manager.filter(
            username=username.strip(), warehouse_access__isnull=True
        ).first()

    def get(self, request):
        if not self._administrator(request):
            return Response({"detail": "Chỉ Quản trị viên được quản lý truy cập."}, status=403)
        subject = self._subject(request.query_params.get("username"))
        if subject is None:
            return Response({"detail": "Không tìm thấy tài khoản."}, status=404)
        response = Response(_response_payload(subject))
        response["Cache-Control"] = "no-store"
        return response

    def post(self, request):
        if not self._administrator(request):
            return Response({"detail": "Chỉ Quản trị viên được quản lý truy cập."}, status=403)
        data = request.data
        if not isinstance(data, dict):
            return Response({"detail": "Dữ liệu không hợp lệ."}, status=400)
        subject = self._subject(data.get("username"))
        if subject is None:
            return Response({"detail": "Không tìm thấy tài khoản."}, status=404)
        reason = data.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            return Response({"detail": "Cần nhập lý do thay đổi."}, status=400)
        operation = data.get("operation")
        kind = data.get("kind")
        if operation not in ("grant", "revoke") or kind not in (
            "profile", "action", "location"
        ):
            return Response({"detail": "Thao tác không hợp lệ."}, status=400)

        try:
            if kind == "profile":
                profile = data.get("profile")
                if profile not in StaffProfile.values:
                    raise ValueError("Hồ sơ quyền không hợp lệ.")
                service = grant_profile if operation == "grant" else revoke_profile
                service(actor=request.user, subject=subject, profile=profile, reason=reason)
            elif kind == "action":
                profile = data.get("profile")
                allowed_actions = {
                    VIEW_STOCK_ACTION: set(StaffProfile.values),
                    CREATE_PO_ACTION: {StaffProfile.PURCHASING},
                    SEND_PO_ACTION: {StaffProfile.PURCHASING},
                    APPROVE_PO_ACTION: {StaffProfile.MANAGEMENT},
                    CREATE_SUPPLIER_PRICE_ACTION: {StaffProfile.PURCHASING},
                    APPROVE_SUPPLIER_PRICE_ACTION: {StaffProfile.MANAGEMENT},
                    VIEW_LOCATION_CATALOG: set(LOCATION_CATALOG_PROFILES),
                    CREATE_LOCATION_CATALOG: set(LOCATION_CATALOG_PROFILES),
                    EDIT_LOCATION_CATALOG: set(LOCATION_CATALOG_PROFILES),
                    STATUS_LOCATION_CATALOG: set(LOCATION_CATALOG_PROFILES),
                    MAP_LOCATION_CATALOG: set(LOCATION_CATALOG_PROFILES),
                }
                allowed_actions.update({code: profiles for code, profiles in TRANSFER_ACTIONS.values()})
                allowed_actions.update({code: profiles for code, profiles in STOCKTAKE_ACTIONS.values()})
                allowed_actions.update({code: {profile} for code, (profile, _) in DELIVERY_RETURN_ACTIONS.items()})
                action_code = data.get("action_code")
                if profile not in allowed_actions.get(action_code, set()):
                    raise ValueError("Quyền thao tác không hợp lệ.")
                service = grant_action if operation == "grant" else revoke_action
                service(
                    actor=request.user, subject=subject, profile=profile,
                    action_code=action_code, reason=reason,
                )
            else:
                location_code = data.get("location_code")
                if not isinstance(location_code, str) or not location_code.strip():
                    raise ValueError("Mã điểm tồn không hợp lệ.")
                location = StockLocation.objects.filter(code__iexact=location_code.strip()).first()
                if location is None:
                    raise ValueError("Không tìm thấy điểm tồn.")
                service = grant_location if operation == "grant" else revoke_location
                service(actor=request.user, subject=subject, location=location, reason=reason)
        except ValueError as error:
            return Response({"detail": str(error)}, status=400)

        response = Response(_response_payload(subject))
        response["Cache-Control"] = "no-store"
        return response
