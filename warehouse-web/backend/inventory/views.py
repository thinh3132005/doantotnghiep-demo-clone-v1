from datetime import date, datetime, time, timedelta, timezone as datetime_timezone
import re

from django.core.exceptions import ValidationError
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db.models import Q
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .ledger import read_stock_snapshot
from .models import StockLedgerEntry, StockLocation
from .permissions import can_view_stock
from .receiving import read_incoming_quantity, transfer_incoming_quantity


def _format_quantity(value):
    return f"{value:.6f}"


class StockSnapshotView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    stock_permission = staticmethod(can_view_stock)

    def get(self, request):
        location_code = request.query_params.get("location", "").strip()
        sku = request.query_params.get("sku", "").strip()
        if not location_code or not sku:
            return Response({"detail": "Cần mã điểm tồn và SKU."}, status=400)
        location = StockLocation.objects.filter(code__iexact=location_code).first()
        if location is None:
            return Response({"detail": "Không tìm thấy điểm tồn."}, status=404)
        if not self.stock_permission(request.user, location):
            return Response({"detail": "Không có quyền xem tồn tại điểm này."}, status=403)
        try:
            snapshot = read_stock_snapshot(location=location, sku=sku)
        except ValidationError:
            return Response({"detail": "Không tìm thấy SKU."}, status=404)
        return Response(
            {
                "location_code": snapshot["location_code"],
                "sku": snapshot["sku"],
                **{
                    key: _format_quantity(snapshot[key])
                    for key in ("physical", "reserved", "quarantined", "available")
                },
                "transfer_incoming": _format_quantity(transfer_incoming_quantity(location=location, sku=snapshot["sku"])),
                "incoming": _format_quantity(read_incoming_quantity(location=location, sku=snapshot["sku"])),
                "lots": [
                    {
                        "lot_id": row["lot_id"],
                        "supplier_lot_code": row["supplier_lot_code"],
                        "expires_on": row["expires_on"].isoformat() if row["expires_on"] else None,
                        **{
                            key: _format_quantity(row[key])
                            for key in ("physical", "reserved", "quarantined", "available")
                        },
                    }
                    for row in snapshot["lots"]
                ],
            }
        )


class StockLedgerHistoryView(APIView):
    """Read one assigned location's append-only stock ledger."""

    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]
    page_size = 20

    stock_permission = staticmethod(can_view_stock)

    def get(self, request):
        location_code = request.query_params.get("location", "").strip()
        if not location_code:
            return Response({"detail": "Cần mã điểm tồn."}, status=400)
        location = StockLocation.objects.filter(code__iexact=location_code).first()
        if location is None:
            return Response({"detail": "Không tìm thấy điểm tồn."}, status=404)
        if not self.stock_permission(request.user, location):
            return Response({"detail": "Không có quyền xem lịch sử tại điểm này."}, status=403)

        entries = StockLedgerEntry.objects.filter(location=location)
        sku = request.query_params.get("sku", "").strip()
        if sku:
            entries = entries.filter(lot__product__sku__iexact=sku)

        lot_id = request.query_params.get("lot_id", "").strip()
        if lot_id:
            if not lot_id.isascii() or not lot_id.isdecimal() or len(lot_id) > 18 or int(lot_id) < 1:
                return Response({"detail": "Mã lô nội bộ không hợp lệ."}, status=400)
            entries = entries.filter(lot_id=int(lot_id))

        movement = request.query_params.get("movement", "").strip()
        movement_fields = {
            "physical_in": Q(physical_delta__gt=0),
            "physical_out": Q(physical_delta__lt=0),
            "reserved_in": Q(reserved_delta__gt=0),
            "reserved_out": Q(reserved_delta__lt=0),
            "quarantined_in": Q(quarantined_delta__gt=0),
            "quarantined_out": Q(quarantined_delta__lt=0),
        }
        if movement:
            if movement not in movement_fields:
                return Response({"detail": "Loại biến động không hợp lệ."}, status=400)
            entries = entries.filter(movement_fields[movement])

        if any(
            key in request.query_params and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", request.query_params[key])
            for key in ("from", "to")
        ):
            return Response({"detail": "Ngày phải có định dạng YYYY-MM-DD."}, status=400)
        try:
            from_date = date.fromisoformat(request.query_params["from"]) if "from" in request.query_params else None
            to_date = date.fromisoformat(request.query_params["to"]) if "to" in request.query_params else None
        except ValueError:
            return Response({"detail": "Ngày phải có định dạng YYYY-MM-DD."}, status=400)
        if from_date and to_date and from_date > to_date:
            return Response({"detail": "Ngày bắt đầu không được sau ngày kết thúc."}, status=400)
        if from_date:
            entries = entries.filter(occurred_at__gte=datetime.combine(from_date, time.min, datetime_timezone.utc))
        if to_date and to_date < date.max:
            entries = entries.filter(occurred_at__lt=datetime.combine(to_date + timedelta(days=1), time.min, datetime_timezone.utc))

        ordering = request.query_params.get("ordering", "desc")
        if ordering not in ("asc", "desc"):
            return Response({"detail": "Thứ tự thời gian không hợp lệ."}, status=400)
        order_fields = ("occurred_at", "id") if ordering == "asc" else ("-occurred_at", "-id")
        entries = entries.select_related("location", "lot__product", "actor").order_by(*order_fields)
        paginator = Paginator(entries, self.page_size)
        try:
            page = paginator.page(request.query_params.get("page", "1"))
        except (PageNotAnInteger, EmptyPage):
            return Response({"detail": "Trang không hợp lệ."}, status=400)

        return Response({
            "count": paginator.count,
            "page": page.number,
            "page_size": self.page_size,
            "pages": paginator.num_pages,
            "results": [
                {
                    "id": entry.id,
                    "occurred_at": entry.occurred_at.isoformat().replace("+00:00", "Z"),
                    "location_code": entry.location.code,
                    "sku": entry.lot.product.sku,
                    "lot_id": entry.lot_id,
                    "supplier_lot_code": entry.lot.supplier_lot_code,
                    "physical_delta": _format_quantity(entry.physical_delta),
                    "reserved_delta": _format_quantity(entry.reserved_delta),
                    "quarantined_delta": _format_quantity(entry.quarantined_delta),
                    "actor": entry.actor.get_username() if entry.actor_id else entry.system_actor,
                    "reason": entry.reason,
                    "reference": entry.reference,
                }
                for entry in page.object_list
            ],
        })
