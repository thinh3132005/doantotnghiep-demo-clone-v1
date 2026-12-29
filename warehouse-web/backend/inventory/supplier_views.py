"""Supplier directory endpoints for chain purchasing staff."""

import json
from hashlib import sha256

from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from access_audit.models import AuditEntry, StaffProfile

from .models import Supplier
from .warehouse_access import is_local_staff
from .permissions import (
    APPROVE_SUPPLIER_PRICE_ACTION,
    APPROVE_PO_ACTION,
    CREATE_PO_ACTION,
    CREATE_SUPPLIER_PRICE_ACTION,
    has_chain_purchase_action,
)


def _supplier_payload(supplier):
    return {
        "code": supplier.code,
        "name": supplier.name,
        "contact_name": supplier.contact_name,
        "email": supplier.email,
        "phone": supplier.phone,
        "address": supplier.address,
        "is_active": supplier.is_active,
    }


def _required_text(value, label, maximum):
    if not isinstance(value, str) or "\x00" in value or not value.strip() or len(value.strip()) > maximum:
        raise ValidationError(f"{label} không hợp lệ.")
    return value.strip()


def _optional_text(value, label, maximum):
    if value is None:
        value = ""
    if not isinstance(value, str) or "\x00" in value or len(value.strip()) > maximum:
        raise ValidationError(f"{label} không hợp lệ.")
    return value.strip()


def _read_supplier_data(data, existing=None):
    if not isinstance(data, dict):
        raise ValidationError("Dữ liệu nhà cung cấp không hợp lệ.")
    code = _required_text(data.get("code"), "Mã nhà cung cấp", 128)
    if "/" in code or "\\" in code or code in (".", ".."):
        raise ValidationError("Mã nhà cung cấp không hợp lệ.")
    name = _required_text(data.get("name"), "Tên nhà cung cấp", 255)
    contact_name = _optional_text(data.get("contact_name", ""), "Người liên hệ", 255)
    contact_field = _required_text if existing is None else _optional_text
    email = contact_field(data.get("email"), "Email", 254).lower()
    phone = contact_field(data.get("phone"), "Số điện thoại", 64)
    address = contact_field(data.get("address"), "Địa chỉ", 4000)
    is_active = data.get("is_active", existing.is_active if existing else True)
    if type(is_active) is not bool:
        raise ValidationError("Trạng thái nhà cung cấp không hợp lệ.")
    if email:
        try:
            validate_email(email)
        except ValidationError as error:
            raise ValidationError("Email nhà cung cấp không hợp lệ.") from error
    return {
        "code": code,
        "name": name,
        "contact_name": contact_name,
        "email": email,
        "phone": phone,
        "address": address,
        "is_active": is_active,
    }


def _can_manage_suppliers(user):
    if is_local_staff(user):
        return False
    return has_chain_purchase_action(user, StaffProfile.PURCHASING, CREATE_PO_ACTION)


def _can_view_suppliers(user):
    return any((
        has_chain_purchase_action(user, StaffProfile.PURCHASING, CREATE_PO_ACTION),
        has_chain_purchase_action(user, StaffProfile.MANAGEMENT, APPROVE_PO_ACTION),
        has_chain_purchase_action(user, StaffProfile.PURCHASING, CREATE_SUPPLIER_PRICE_ACTION),
        has_chain_purchase_action(user, StaffProfile.MANAGEMENT, APPROVE_SUPPLIER_PRICE_ACTION),
    ))


def _reason(data):
    if not isinstance(data, dict):
        raise ValidationError("Dữ liệu yêu cầu không hợp lệ.")
    return _required_text(data.get("reason"), "Lý do", 2000)


def _audit_supplier(*, actor, supplier, before, after, reason, action):
    AuditEntry.objects.create(
        actor=actor,
        action=action,
        target_kind="supplier",
        target_id=str(supplier.pk),
        before_state=before,
        after_state=after,
        reason=reason,
    )


def _page(queryset, number):
    paginator = Paginator(queryset, 20)
    page = paginator.get_page(number)
    return page.object_list, {
        "page": page.number, "pages": paginator.num_pages, "count": paginator.count,
    }


def _code_locked(supplier):
    return supplier.purchaseorder_set.exists() or supplier.supplierpriceversion_set.exists()


def _supplier_etag(supplier):
    data = json.dumps([supplier.pk, _supplier_payload(supplier)], sort_keys=True).encode()
    return f'"{sha256(data).hexdigest()}"'


def _audit_payload(entry):
    return {
        "id": entry.pk,
        "actor": entry.actor.get_username() if entry.actor else entry.system_actor,
        "at": entry.occurred_at.isoformat(),
        "action": entry.action,
        "reason": entry.reason,
        "before": entry.before_state,
        "after": entry.after_state,
    }


class SupplierListView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _can_view_suppliers(request.user):
            return Response({"detail": "Không có quyền quản lý nhà cung cấp."}, status=403)
        suppliers = Supplier.objects.order_by("code", "id")
        params = request.query_params
        context = params.get("context", "")
        status = params.get("status", "all")
        if context not in ("", "po") or status not in ("all", "active", "inactive"):
            return Response({"detail": "Bộ lọc nhà cung cấp không hợp lệ."}, status=400)
        can_manage = _can_manage_suppliers(request.user)
        if context == "po":
            if not has_chain_purchase_action(request.user, StaffProfile.PURCHASING, CREATE_PO_ACTION):
                return Response({"detail": "Không có quyền lập đơn mua hàng."}, status=403)
            suppliers = suppliers.filter(is_active=True)
        elif status != "all":
            suppliers = suppliers.filter(is_active=status == "active")

        query = params.get("q", "").strip()
        if "\x00" in query or len(query) > 255:
            return Response({"detail": "Từ khóa tìm kiếm không hợp lệ."}, status=400)
        payload = {}
        if context == "po":
            exact = suppliers.filter(code__iexact=query).first() if query else None
            payload["exact"] = _supplier_payload(exact) if exact else None
        if query:
            suppliers = suppliers.filter(Q(code__icontains=query) | Q(name__icontains=query))
        # Existing price management loads the complete directory without parameters.
        if any(key in params for key in ("context", "status", "q", "page")):
            suppliers, pagination = _page(suppliers, params.get("page"))
            payload.update(pagination, can_manage=can_manage)
        payload["results"] = [_supplier_payload(item) for item in suppliers]
        response = Response(payload)
        response["Cache-Control"] = "no-store"
        return response

    def post(self, request):
        if not _can_manage_suppliers(request.user):
            return Response({"detail": "Không có quyền quản lý nhà cung cấp."}, status=403)
        try:
            values = _read_supplier_data(request.data)
            reason = _reason(request.data)
            with transaction.atomic():
                if Supplier.objects.filter(code__iexact=values["code"]).exists():
                    return Response({"detail": "Mã nhà cung cấp đã tồn tại."}, status=409)
                supplier = Supplier.objects.create(**values)
                after = _supplier_payload(supplier)
                _audit_supplier(
                    actor=request.user, supplier=supplier, before={}, after=after,
                    reason=reason, action="inventory.supplier.created",
                )
        except IntegrityError:
            return Response({"detail": "Mã nhà cung cấp đã tồn tại."}, status=409)
        except ValidationError as error:
            return Response({"detail": error.messages[0]}, status=400)
        return Response(after, status=201)


class SupplierDetailView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def _get(self, code, lock=False):
        query = Supplier.objects
        if lock:
            query = query.select_for_update()
        supplier = query.filter(code__iexact=code).first()
        if supplier is None:
            return None
        return supplier

    def get(self, request, code):
        if not _can_view_suppliers(request.user):
            return Response({"detail": "Không có quyền quản lý nhà cung cấp."}, status=403)
        supplier = self._get(code)
        if supplier is None:
            return Response({"detail": "Không tìm thấy nhà cung cấp."}, status=404)
        revision = _supplier_etag(supplier)
        payload = {**_supplier_payload(supplier), "code_locked": _code_locked(supplier), "revision": revision}
        if "history_page" in request.query_params:
            entries = AuditEntry.objects.filter(
                target_kind="supplier", target_id=str(supplier.pk),
                action__in=("inventory.supplier.created", "inventory.supplier.updated"),
            ).select_related("actor").order_by("-occurred_at", "-id")
            entries, pagination = _page(entries, request.query_params["history_page"])
            payload["history"] = {**pagination, "results": [_audit_payload(entry) for entry in entries]}
        response = Response(payload)
        response["Cache-Control"] = "no-store"
        return response

    def put(self, request, code):
        if not _can_manage_suppliers(request.user):
            return Response({"detail": "Không có quyền quản lý nhà cung cấp."}, status=403)
        try:
            reason = _reason(request.data)
            with transaction.atomic():
                supplier = self._get(code, lock=True)
                if supplier is None:
                    return Response({"detail": "Không tìm thấy nhà cung cấp."}, status=404)
                revision = request.headers.get("If-Match")
                if revision is not None and revision != _supplier_etag(supplier):
                    return Response({"detail": "Hồ sơ đã thay đổi. Hãy đối chiếu hồ sơ mới trước khi lưu lại."}, status=412)
                values = _read_supplier_data(request.data, existing=supplier)
                before = _supplier_payload(supplier)
                if values["code"] != supplier.code and _code_locked(supplier):
                    return Response({"detail": "Mã đã được sử dụng trong đơn mua hoặc bảng giá."}, status=409)
                if Supplier.objects.filter(code__iexact=values["code"]).exclude(pk=supplier.pk).exists():
                    return Response({"detail": "Mã nhà cung cấp đã tồn tại."}, status=409)
                for field, value in values.items():
                    setattr(supplier, field, value)
                supplier.save()
                after = _supplier_payload(supplier)
                _audit_supplier(
                    actor=request.user, supplier=supplier, before=before, after=after,
                    reason=reason, action="inventory.supplier.updated",
                )
        except IntegrityError:
            return Response({"detail": "Mã nhà cung cấp đã tồn tại."}, status=409)
        except ValidationError as error:
            return Response({"detail": error.messages[0]}, status=400)
        return Response(after)
