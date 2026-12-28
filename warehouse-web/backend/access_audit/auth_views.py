"""Session sign-in for the internal Admin Panel."""

import json

from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from inventory.permissions import (
    APPROVE_PO_ACTION,
    APPROVE_SUPPLIER_PRICE_ACTION,
    CREATE_PO_ACTION,
    CREATE_SUPPLIER_PRICE_ACTION,
    SEND_PO_ACTION,
    VIEW_STOCK_ACTION,
    can_view_stock,
    has_chain_purchase_action,
)
from inventory.transfer_views import access as transfer_access
from inventory.stocktake_permissions import access as stocktake_access
from inventory.delivery_return_permissions import access as delivery_return_access
from inventory.location_catalog import grants as location_catalog_grants
from inventory.product_catalog import can_read_catalog
from inventory.warehouse_access import (
    ADMINISTER, CATALOG_READ, has_action, points_for, role_codes,
)
from inventory.models import StockLocation
from inventory.receiving import can_receive_at
from inventory.qc import (APPROVE_EXCEPTION, CHECK, CONFIGURE, RECORD_DISCREPANCY,
                          RELEASE, RESOLVE_DISCREPANCY, VERIFY, has_qc_action)

from .models import (
    StaffProfile,
    StaffProfileGrant,
)


def _profiles(user):
    access = getattr(user, "warehouse_access", None)
    if access and not access.legacy:
        return []
    return list(
        StaffProfileGrant.objects.filter(user=user).order_by("profile").values_list(
            "profile", flat=True
        )
    )


def _available_areas(user, profiles):
    """Expose only areas with a currently implemented, usable screen."""

    areas = []
    if has_action(user, ADMINISTER) or StaffProfile.ADMINISTRATION in profiles or StaffProfile.MANAGEMENT in profiles:
        areas.append("admin")
    if _stock_access(user) or has_action(user, CATALOG_READ):
        areas.append("warehouse")
    elif _purchase_actions(user) or _receipt_access(user) or _qc_actions(user) or transfer_access(user) or stocktake_access(user) or delivery_return_access(user) or location_catalog_grants(user):
        areas.append("warehouse")
    return areas


def _stock_access(user):
    return has_action(user, VIEW_STOCK_ACTION) and points_for(user).exists()


def _receiving_access(user):
    central = StockLocation.objects.filter(is_central=True).first()
    return bool(central and can_receive_at(user, central))


def _receipt_access(user):
    central = StockLocation.objects.filter(is_central=True).first()
    return bool(central and (can_receive_at(user, central) or can_view_stock(user, central)))


def _purchase_actions(user):
    return [code for profile, code in (
        (StaffProfile.PURCHASING, CREATE_PO_ACTION),
        (StaffProfile.PURCHASING, SEND_PO_ACTION),
        (StaffProfile.MANAGEMENT, APPROVE_PO_ACTION),
        (StaffProfile.PURCHASING, CREATE_SUPPLIER_PRICE_ACTION),
        (StaffProfile.MANAGEMENT, APPROVE_SUPPLIER_PRICE_ACTION),
    ) if has_chain_purchase_action(user, profile, code)]


def _qc_actions(user):
    from inventory.warehouse_access import CHECKLIST
    central = StockLocation.objects.filter(is_central=True).first()
    if central is None:
        return []
    return [code for code in (CONFIGURE, CHECK, CHECKLIST, RELEASE, VERIFY, RECORD_DISCREPANCY,
                              RESOLVE_DISCREPANCY, APPROVE_EXCEPTION)
            if has_qc_action(user, code, central)]


def _warehouse_session(user):
    from inventory.permissions import can_view_stock
    from inventory.warehouse_access import is_local_staff, SUGGEST_TRANSFER, SUGGEST_PURCHASE
    central = StockLocation.objects.filter(is_central=True, is_active=True).first() if is_local_staff(user) else None
    kinds = [kind for kind, action in (("TRANSFER", SUGGEST_TRANSFER), ("PURCHASE", SUGGEST_PURCHASE))
             if central and can_view_stock(user, central) and has_action(user, action)]
    return {
        "suggestion_kinds": kinds,
        "warehouse_roles": role_codes(user),
        "warehouse_catalog_access": can_read_catalog(user) if user.is_authenticated else False,
        "warehouse_access_admin": has_action(user, ADMINISTER),
    }


@require_GET
@ensure_csrf_cookie
@never_cache
def admin_session(request):
    user = request.user
    profiles = _profiles(user) if user.is_authenticated and user.is_active else []
    authenticated = bool(profiles or role_codes(user))
    return JsonResponse(
        {
            "authenticated": authenticated,
            "username": user.get_username() if authenticated else None,
            "profiles": profiles,
            **_warehouse_session(user),
            "areas": _available_areas(user, profiles) if authenticated else [],
            "purchase_actions": _purchase_actions(user) if authenticated else [],
            "stock_access": _stock_access(user) if authenticated else False,
            "receiving_access": _receiving_access(user) if authenticated else False,
            "receipt_access": _receipt_access(user) if authenticated else False,
            "qc_actions": _qc_actions(user) if authenticated else [],
            "location_catalog_actions": sorted(location_catalog_grants(user)) if authenticated else [],
            "transfer_access": transfer_access(user) if authenticated else False,
            "stocktake_access": stocktake_access(user) if authenticated else False,
            "delivery_return_access": delivery_return_access(user) if authenticated else False,
            "csrf_token": get_token(request),
        }
    )


@csrf_protect
@require_POST
@never_cache
def admin_login(request):
    try:
        credentials = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"detail": "Dữ liệu đăng nhập không hợp lệ."}, status=400)
    if not isinstance(credentials, dict) or not all(
        isinstance(credentials.get(key), str) for key in ("username", "password")
    ):
        return JsonResponse({"detail": "Dữ liệu đăng nhập không hợp lệ."}, status=400)
    raw_id = credentials["username"].strip()
    password = credentials["password"]
    if not raw_id:
        return JsonResponse({"detail": "Vui lòng nhập tên đăng nhập hoặc email."}, status=400)

    UserModel = get_user_model()
    if "@" in raw_id:
        matched = UserModel.objects.filter(email__iexact=raw_id, is_active=True).order_by("id").first()
        if matched is None:
            return JsonResponse({"detail": "Tài khoản hoặc mật khẩu không hợp lệ."}, status=401)
        auth_data = {"username": matched.get_username(), "password": password}
    else:
        matched = UserModel.objects.filter(username__iexact=raw_id, is_active=True).order_by("id").first()
        auth_data = {"username": matched.get_username() if matched else raw_id, "password": password}

    form = AuthenticationForm(request, data=auth_data)
    if not form.is_valid() or not (_profiles(form.get_user()) or role_codes(form.get_user())):
        return JsonResponse({"detail": "Tài khoản hoặc mật khẩu không hợp lệ."}, status=401)
    login(request, form.get_user())
    profiles = _profiles(form.get_user())
    return JsonResponse(
        {
            "authenticated": True,
            "username": form.get_user().get_username(),
            "profiles": profiles,
            "email": form.get_user().email,
            **_warehouse_session(form.get_user()),
            "areas": _available_areas(form.get_user(), profiles),
            "purchase_actions": _purchase_actions(form.get_user()),
            "stock_access": _stock_access(form.get_user()),
            "receiving_access": _receiving_access(form.get_user()),
            "receipt_access": _receipt_access(form.get_user()),
            "qc_actions": _qc_actions(form.get_user()),
            "location_catalog_actions": sorted(location_catalog_grants(form.get_user())),
            "transfer_access": transfer_access(form.get_user()),
            "stocktake_access": stocktake_access(form.get_user()),
            "delivery_return_access": delivery_return_access(form.get_user()),
            "csrf_token": get_token(request),
        }
    )


@csrf_protect
@require_POST
@never_cache
def admin_logout(request):
    logout(request)
    return JsonResponse(
        {"authenticated": False, "profiles": [], "areas": [], "purchase_actions": [], "stock_access": False, "receiving_access": False, "receipt_access": False, "qc_actions": [], "location_catalog_actions": [], "transfer_access": False, "stocktake_access": False, "delivery_return_access": False, "csrf_token": get_token(request)}
    )
