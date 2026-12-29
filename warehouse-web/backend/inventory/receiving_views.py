from django.core.exceptions import ValidationError
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import PurchaseOrder, PurchaseReceipt, StockLocation
from .permissions import can_view_stock
from .receiving import (
    _order_receiving_payload, _receipt_payload, can_receive_at, post_purchase_receipt,
)


class PurchaseReceiptView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        central = StockLocation.objects.filter(is_central=True).first()
        if central is None:
            return Response({"detail": "Chưa cấu hình kho trung tâm."}, status=404)
        can_receive = can_receive_at(request.user, central)
        if not (can_receive or can_view_stock(request.user, central)):
            return Response({"detail": "Không có quyền xem phiếu nhận tại kho trung tâm."}, status=403)
        po_code = request.query_params.get("po", "").strip()
        receipts = PurchaseReceipt.objects.filter(order__destination=central)
        orders = PurchaseOrder.objects.filter(destination=central, status=PurchaseOrder.Status.APPROVED)
        if po_code:
            receipts = receipts.filter(order__code__iexact=po_code)
            orders = orders.filter(code__iexact=po_code)
        response = Response({
            "location_code": central.code,
            "can_receive": can_receive,
            "orders": [_order_receiving_payload(order) for order in
                       orders.select_related("supplier", "destination").order_by("-approved_at", "-id")[:50]],
            "receipts": [_receipt_payload(receipt) for receipt in
                         receipts.select_related("order__supplier", "order__destination", "received_by")
                         .order_by("-received_at", "-id")[:100]],
        })
        response["Cache-Control"] = "no-store"
        return response

    def post(self, request):
        if not isinstance(request.data, dict):
            return Response({"detail": "Dữ liệu không hợp lệ."}, status=400)
        try:
            result = post_purchase_receipt(
                actor=request.user, code=request.data.get("code"),
                request_id=request.data.get("request_id"),
                po_code=request.data.get("po_code"),
                supplier_code=request.data.get("supplier_code"),
                supplier_document_number=request.data.get("supplier_document_number"),
                supplier_document_date=request.data.get("supplier_document_date"),
                lines=request.data.get("lines"),
            )
        except PermissionError as error:
            return Response({"detail": str(error)}, status=403)
        except (ValidationError, ValueError) as error:
            message = error.messages[0] if isinstance(error, ValidationError) else str(error)
            return Response({"detail": message}, status=400)
        response = Response(result, status=201)
        response["Cache-Control"] = "no-store"
        return response
