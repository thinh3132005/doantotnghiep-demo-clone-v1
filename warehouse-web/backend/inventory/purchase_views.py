from django.http import HttpResponse
from django.utils.text import slugify
from django.core.exceptions import ValidationError
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from access_audit.models import StaffProfile

from .models import PurchaseOrder, Supplier
from .permissions import (
    APPROVE_PO_ACTION,
    APPROVE_SUPPLIER_PRICE_ACTION,
    CREATE_PO_ACTION,
    CREATE_SUPPLIER_PRICE_ACTION,
    SEND_PO_ACTION,
    has_chain_purchase_action,
)
from .purchasing import _order_payload, approve_purchase_order, create_purchase_order
from .purchase_delivery import (
    get_approved_order,
    record_supplier_response,
    send_purchase_order,
)
from .purchase_closure import ClosureConflict, change_purchase_closure, closure_details
from .purchase_documents import render_purchase_order_pdf
from .purchase_price_options import effective_approved_prices


def _error(error):
    if isinstance(error, ValidationError):
        return error.messages[0]
    return str(error)


def _can_view_orders(user):
    return any((
        has_chain_purchase_action(user, StaffProfile.PURCHASING, CREATE_PO_ACTION),
        has_chain_purchase_action(user, StaffProfile.MANAGEMENT, APPROVE_PO_ACTION),
        has_chain_purchase_action(user, StaffProfile.PURCHASING, SEND_PO_ACTION),
    ))


def _price_options(prices):
    return [
        {"id": price.id, "supplier_code": price.supplier.code, "sku": price.product.sku,
         "version": price.version, "unit_price": f"{price.unit_price:.6f}"}
        for price in prices.order_by("supplier__code", "product__sku", "id")
    ]


class PurchaseOrderView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        can_create = has_chain_purchase_action(request.user, StaffProfile.PURCHASING, CREATE_PO_ACTION)
        can_approve = has_chain_purchase_action(request.user, StaffProfile.MANAGEMENT, APPROVE_PO_ACTION)
        can_send = has_chain_purchase_action(request.user, StaffProfile.PURCHASING, SEND_PO_ACTION)
        can_create_price = has_chain_purchase_action(
            request.user, StaffProfile.PURCHASING, CREATE_SUPPLIER_PRICE_ACTION
        )
        can_approve_price = has_chain_purchase_action(
            request.user, StaffProfile.MANAGEMENT, APPROVE_SUPPLIER_PRICE_ACTION
        )
        if not (can_create or can_approve or can_send or can_create_price or can_approve_price):
            return Response({"detail": "Không có quyền xem PO cấp chuỗi."}, status=403)
        prices = effective_approved_prices().select_related("supplier", "product")
        include_options = can_create and request.query_params.get("include_options") != "0"
        if "supplier_code" in request.query_params:
            if not can_create:
                return Response({"detail": "Không có quyền lập đơn mua hàng."}, status=403)
            supplier_code = request.query_params["supplier_code"].strip()
            if "\x00" in supplier_code or len(supplier_code) > 128:
                return Response({"detail": "Mã nhà cung cấp không hợp lệ."}, status=400)
            supplier = Supplier.objects.filter(
                code__iexact=supplier_code, is_active=True,
            ).first()
            if supplier is None:
                return Response({"detail": "Không tìm thấy nhà cung cấp đang hoạt động."}, status=404)
            response = Response({"prices": _price_options(prices.filter(supplier=supplier))})
            response["Cache-Control"] = "no-store"
            return response
        orders = []
        if can_create or can_approve or can_send:
            orders = PurchaseOrder.objects.select_related(
                "supplier", "destination", "created_by", "approved_by"
            ).order_by("-created_at", "-id")[:50]
        response = Response({
            "can_create": can_create,
            "can_approve": can_approve,
            "can_send": can_send,
            "can_create_price": can_create_price,
            "can_approve_price": can_approve_price,
            "suppliers": list(Supplier.objects.filter(is_active=True).order_by("code").values("code", "name")) if include_options else [],
            "prices": _price_options(prices) if include_options else [],
            "results": [{**_order_payload(order), "closure": closure_details(order, request.user)} for order in orders],
        })
        response["Cache-Control"] = "no-store"
        return response

    def post(self, request):
        if not isinstance(request.data, dict):
            return Response({"detail": "Dữ liệu không hợp lệ."}, status=400)
        try:
            result = create_purchase_order(
                actor=request.user, code=request.data.get("code"),
                supplier_code=request.data.get("supplier_code"),
                lines=request.data.get("lines"), reason=request.data.get("reason"),
                requested_delivery_date=request.data.get("requested_delivery_date"),
                notes=request.data.get("notes", ""),
            )
        except PermissionError as error:
            return Response({"detail": str(error)}, status=403)
        except (ValidationError, ValueError) as error:
            return Response({"detail": _error(error)}, status=400)
        return Response(result, status=201)


class PurchaseOrderApproveView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, code):
        try:
            result = approve_purchase_order(
                actor=request.user, code=code,
                reason=request.data.get("reason") if isinstance(request.data, dict) else None,
            )
        except PermissionError as error:
            return Response({"detail": str(error)}, status=403)
        except (ValidationError, ValueError) as error:
            return Response({"detail": _error(error)}, status=400)
        return Response(result)


class PurchaseOrderDetailView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, code):
        if not _can_view_orders(request.user):
            return Response({"detail": "Không có quyền xem PO cấp chuỗi."}, status=403)
        order = PurchaseOrder.objects.select_related(
            "supplier", "destination", "created_by", "approved_by"
        ).filter(code__iexact=code).first()
        if order is None:
            return Response({"detail": "Không tìm thấy PO."}, status=404)
        response = Response({**_order_payload(order), "closure": closure_details(order, request.user)})
        response["Cache-Control"] = "no-store"
        return response


class PurchaseOrderClosureView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, code):
        if not _can_view_orders(request.user):
            return Response({"detail": "Không có quyền xử lý đơn mua."}, status=403)
        if not isinstance(request.data, dict):
            return Response({"detail": "Dữ liệu không hợp lệ."}, status=400)
        try:
            result = change_purchase_closure(actor=request.user, code=code, data=request.data)
        except PermissionError as error:
            return Response({"detail": str(error)}, status=403)
        except ClosureConflict as error:
            return Response({"detail": _error(error)}, status=409)
        except ValidationError as error:
            return Response({"detail": _error(error)}, status=400)
        return Response(result, headers={"Cache-Control": "no-store"})


class PurchaseOrderPdfView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, code):
        if not _can_view_orders(request.user):
            return Response({"detail": "Không có quyền xem PO cấp chuỗi."}, status=403)
        try:
            order = get_approved_order(code)
            content = render_purchase_order_pdf(order)
        except (ValidationError, ValueError) as error:
            return Response({"detail": _error(error)}, status=400)
        response = HttpResponse(content, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{slugify(order.code) or "PO"}.pdf"'
        response["Cache-Control"] = "no-store"
        return response


class PurchaseOrderSendView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, code):
        try:
            result = send_purchase_order(actor=request.user, code=code)
        except PermissionError as error:
            return Response({"detail": str(error)}, status=403)
        except (ValidationError, ValueError) as error:
            return Response({"detail": _error(error)}, status=400)
        response = Response(result)
        response["Cache-Control"] = "no-store"
        return response


class PurchaseOrderSupplierResponseView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, code):
        if not isinstance(request.data, dict):
            return Response({"detail": "Dữ liệu không hợp lệ."}, status=400)
        try:
            result = record_supplier_response(
                actor=request.user, code=code,
                response_text=request.data.get("response_text"),
                expected_delivery_date=request.data.get("expected_delivery_date"),
            )
        except PermissionError as error:
            return Response({"detail": str(error)}, status=403)
        except (ValidationError, ValueError) as error:
            return Response({"detail": _error(error)}, status=400)
        response = Response(result, status=201)
        response["Cache-Control"] = "no-store"
        return response
