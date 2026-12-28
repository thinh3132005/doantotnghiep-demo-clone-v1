"""Authenticated API for supplier price version workflow."""

from django.core.exceptions import ValidationError
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from access_audit.models import StaffProfile

from .models import SupplierPriceVersion
from .warehouse_access import is_local_staff
from .permissions import (
    APPROVE_SUPPLIER_PRICE_ACTION,
    CREATE_SUPPLIER_PRICE_ACTION,
    has_chain_purchase_action,
)
from .supplier_prices import (
    approve_supplier_price,
    create_supplier_price_draft_from_rejected,
    create_supplier_price_draft,
    reject_supplier_price,
    submit_supplier_price,
    supplier_price_payload,
    update_supplier_price_draft,
    withdraw_supplier_price_submission,
)


def _error(error):
    if isinstance(error, ValidationError):
        return error.messages[0]
    return str(error)


def _can_create(user):
    return has_chain_purchase_action(
        user, StaffProfile.PURCHASING, CREATE_SUPPLIER_PRICE_ACTION
    )


def _can_approve(user):
    return has_chain_purchase_action(
        user, StaffProfile.MANAGEMENT, APPROVE_SUPPLIER_PRICE_ACTION
    )


class SupplierPriceVersionListView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        can_create = _can_create(request.user)
        can_approve = _can_approve(request.user)
        if not (can_create or can_approve):
            return Response({"detail": "Không có quyền xem bảng giá cấp chuỗi."}, status=403)
        prices = SupplierPriceVersion.objects.select_related(
            "supplier", "product", "created_by", "submitted_by", "approved_by", "rejected_by"
        )
        supplier_code = request.query_params.get("supplier")
        if supplier_code:
            prices = prices.filter(supplier__code__iexact=supplier_code.strip())
        status = request.query_params.get("status")
        if status:
            if status not in SupplierPriceVersion.Status.values:
                return Response({"detail": "Trạng thái phiên bản giá không hợp lệ."}, status=400)
            prices = prices.filter(status=status)
        response = Response({
            "can_create": can_create,
            "own_drafts_only": is_local_staff(request.user),
            "can_approve": can_approve,
            "results": [
                supplier_price_payload(price)
                for price in prices.order_by("-created_at", "-pk")[:200]
            ],
        })
        response["Cache-Control"] = "no-store"
        return response

    def post(self, request):
        try:
            result = create_supplier_price_draft(
                actor=request.user,
                data=request.data,
                reason=request.data.get("reason") if isinstance(request.data, dict) else None,
            )
        except PermissionError as error:
            return Response({"detail": str(error)}, status=403)
        except (ValidationError, ValueError) as error:
            return Response({"detail": _error(error)}, status=400)
        return Response(result, status=201)


class SupplierPriceVersionDetailView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def _price(self, price_id):
        return SupplierPriceVersion.objects.select_related(
            "supplier", "product", "created_by", "submitted_by", "approved_by", "rejected_by"
        ).filter(pk=price_id).first()

    def get(self, request, price_id):
        if not (_can_create(request.user) or _can_approve(request.user)):
            return Response({"detail": "Không có quyền xem bảng giá cấp chuỗi."}, status=403)
        price = self._price(price_id)
        if price is None:
            return Response({"detail": "Không tìm thấy phiên bản giá."}, status=404)
        response = Response(supplier_price_payload(price))
        response["Cache-Control"] = "no-store"
        return response

    def put(self, request, price_id):
        try:
            result = update_supplier_price_draft(
                actor=request.user, price_id=price_id, data=request.data,
                reason=request.data.get("reason") if isinstance(request.data, dict) else None,
            )
        except PermissionError as error:
            return Response({"detail": str(error)}, status=403)
        except (ValidationError, ValueError) as error:
            return Response({"detail": _error(error)}, status=400)
        return Response(result)


class SupplierPriceVersionSubmitView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, price_id):
        try:
            result = submit_supplier_price(
                actor=request.user, price_id=price_id,
                reason=request.data.get("reason") if isinstance(request.data, dict) else None,
            )
        except PermissionError as error:
            return Response({"detail": str(error)}, status=403)
        except (ValidationError, ValueError) as error:
            return Response({"detail": _error(error)}, status=400)
        return Response(result)


class SupplierPriceVersionApproveView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, price_id):
        try:
            result = approve_supplier_price(
                actor=request.user, price_id=price_id,
                reason=request.data.get("reason") if isinstance(request.data, dict) else None,
            )
        except PermissionError as error:
            return Response({"detail": str(error)}, status=403)
        except (ValidationError, ValueError) as error:
            return Response({"detail": _error(error)}, status=400)
        return Response(result)


class SupplierPriceVersionWithdrawView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, price_id):
        try:
            result = withdraw_supplier_price_submission(
                actor=request.user, price_id=price_id
            )
        except PermissionError as error:
            return Response({"detail": str(error)}, status=403)
        except (ValidationError, ValueError) as error:
            return Response({"detail": _error(error)}, status=400)
        return Response(result)


class SupplierPriceVersionRejectView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, price_id):
        try:
            result = reject_supplier_price(
                actor=request.user,
                price_id=price_id,
                reason=request.data.get("reason") if isinstance(request.data, dict) else None,
            )
        except PermissionError as error:
            return Response({"detail": str(error)}, status=403)
        except (ValidationError, ValueError) as error:
            return Response({"detail": _error(error)}, status=400)
        return Response(result)


class SupplierPriceVersionDraftFromRejectedView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, price_id):
        try:
            result = create_supplier_price_draft_from_rejected(
                actor=request.user,
                price_id=price_id,
                data=request.data,
                reason=request.data.get("reason") if isinstance(request.data, dict) else None,
            )
        except PermissionError as error:
            return Response({"detail": str(error)}, status=403)
        except (ValidationError, ValueError) as error:
            return Response({"detail": _error(error)}, status=400)
        return Response(result, status=201)
