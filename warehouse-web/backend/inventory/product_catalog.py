"""Read canonical Sales master data through warehouse-specific permissions."""

from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Exists, F, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Lower
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from access_audit.models import StaffProfile
from sales.models import Product, UnitOfMeasure

from .qc import CONFIGURE, has_qc_action
from .business_time import business_date
from .location_catalog import assigned_points, read_text
from .models import QCDecision, QCPolicyVersion, StockLedgerEntry, StockLocation, StockPosition, Supplier
from .permissions import (
    CREATE_PO_ACTION, CREATE_SUPPLIER_PRICE_ACTION, VIEW_STOCK_ACTION, has_chain_purchase_action,
)
from .purchase_price_options import effective_approved_prices
from .transfer_permissions import allowed as transfer_allowed
from .transfers import effective_source_plans


def unit_payload(unit):
    return {"id": unit.pk, "code": unit.code, "name": unit.name}


def product_payload(product):
    return {
        "id": product.pk, "code": product.sku, "sku": product.sku, "name": product.name,
        "base_unit": unit_payload(product.base_unit),
        "quantity_step": str(product.quantity_step) if product.quantity_step is not None else None,
    }


def can_read_catalog(user):
    return user.is_active and (
        user.staff_location_grants.exists()
        and user.staff_profile_grants.filter(action_grants__action_code=VIEW_STOCK_ACTION).exists()
    )


def transfer_products(products, source):
    today = business_date()
    source_plans = effective_source_plans(source, today)
    plans = source_plans.filter(product_id=OuterRef("pk"))
    # Product currently has no canonical group. The effective policy here is the SKU policy.
    policy = QCPolicyVersion.objects.filter(product_id=OuterRef("lot__product_id"), effective_from__lte=today).filter(
        Q(effective_until__isnull=True) | Q(effective_until__gte=today)
    ).order_by("-effective_from", "-version")
    stock = StockPosition.objects.filter(
        location=source, lot__product_id=OuterRef("pk"), physical__gt=F("reserved") + F("quarantined"),
    ).exclude(lot__supplier_lot_code="").annotate(
        expiry_mode=Subquery(policy.values("expiry_mode")[:1]),
    ).filter(
        Exists(QCDecision.objects.filter(part__lot_id=OuterRef("lot_id"), outcome="RELEASE")),
        Q(lot__expires_on__gte=today) | Q(lot__expires_on__isnull=True, expiry_mode="NOT_APPLICABLE"),
        expiry_mode__isnull=False,
    ).order_by().values("lot__product_id").annotate(
        eligible=Sum(F("physical") - F("reserved") - F("quarantined")),
    )
    return products.filter(
        pk__in=source_plans.order_by().values("product_id"), quantity_step__isnull=False,
    ).alias(
        protected_qty=Subquery(plans.annotate(total=F("planned_demand") + F("safety_stock")).values("total")[:1]),
        eligible_qty=Subquery(stock.values("eligible")),
    ).filter(eligible_qty__gte=F("protected_qty") + F("quantity_step"))


def product_scope(request, products, context):
    user = request.user
    if context == "qc-policy":
        central = StockLocation.objects.filter(is_central=True).first()
        if central is None or not has_qc_action(user, CONFIGURE, central):
            raise PermissionError("Không có quyền tra SKU để cấu hình QC.")
        return products, None
    if context == "supplier-price":
        if not has_chain_purchase_action(user, StaffProfile.PURCHASING, CREATE_SUPPLIER_PRICE_ACTION):
            raise PermissionError("Không có quyền lập bảng giá.")
        return products, None
    if context == "purchase":
        if not has_chain_purchase_action(user, StaffProfile.PURCHASING, CREATE_PO_ACTION):
            raise PermissionError("Không có quyền lập PO.")
        code = read_text(request.query_params, "supplier_code", 128)
        supplier = Supplier.objects.filter(code__iexact=code, is_active=True).first()
        if supplier is None:
            raise LookupError("Không tìm thấy nhà cung cấp đang hoạt động.")
        prices = effective_approved_prices().filter(supplier=supplier)
        return products.filter(Exists(prices.filter(product_id=OuterRef("pk"))), quantity_step__isnull=False), prices
    if context == "transfer":
        source = StockLocation.objects.filter(is_central=True, is_active=True).first()
        if source is None or not user.is_active or not transfer_allowed(user, "create", source):
            raise PermissionError("Không có quyền lập điều chuyển tại kho trung tâm.")
        return transfer_products(products, source), None
    if context in {"history", "stock"}:
        code = read_text(request.query_params, "location", 128)
        point = StockLocation.objects.filter(code__iexact=code, pk__in=assigned_points(user)).first()
        if not can_read_catalog(user) or point is None:
            raise PermissionError("Không có quyền tra cứu tồn tại điểm này.")
        records = StockLedgerEntry.objects if context == "history" else StockPosition.objects
        return products.filter(Exists(records.filter(location=point, lot__product_id=OuterRef("pk")))), None
    if context:
        raise ValidationError("Ngữ cảnh tra cứu không hợp lệ.")
    if not can_read_catalog(user):
        raise PermissionError("Không có quyền xem danh mục chuẩn trong Kho.")
    return products, None


class ProductCatalogView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, kind, item_id=None):
        try:
            products = kind == "products"
            field = "sku" if products else "code"
            serializer = product_payload if products else unit_payload
            context = request.query_params.get("context", "")
            unit = request.query_params.get("unit", "")
            if products:
                queryset, prices = product_scope(request, Product.objects.select_related("base_unit"), context)
                if unit:
                    queryset = queryset.filter(base_unit__code__iexact=read_text(request.query_params, "unit", 64))
            elif kind == "units" and not context and not unit:
                if not can_read_catalog(request.user):
                    raise PermissionError("Không có quyền xem đơn vị tính.")
                queryset, prices = UnitOfMeasure.objects.all(), None
            else:
                raise ValidationError("Danh mục hoặc bộ lọc không hợp lệ.")
            if item_id is not None:
                item = queryset.filter(pk=item_id).first()
                if item is None:
                    raise LookupError("Không tìm thấy hồ sơ trong phạm vi tra cứu.")
                return Response(self._serialize([item], serializer, prices)[item.pk], headers={"Cache-Control": "no-store"})
            q = read_text(request.query_params, "q", 255, optional=True)
            exact = queryset.alias(exact_code=Lower(field)).filter(exact_code=Lower(Value(q))).first() if q else None
            if q:
                queryset = queryset.filter(Q(name__icontains=q) | Q(**{f"{field}__icontains": q}))
            paginator = Paginator(queryset.order_by(field, "pk"), 20)
            page = paginator.get_page(request.query_params.get("page"))
            rows = list(page)
            payload = self._serialize(rows + ([exact] if exact else []), serializer, prices)
            return Response({
                "results": [payload[row.pk] for row in rows], "exact": payload.get(exact.pk) if exact else None,
                "page": page.number, "pages": paginator.num_pages, "count": paginator.count,
            }, headers={"Cache-Control": "no-store"})
        except ValidationError as error:
            return Response({"detail": error.messages[0]}, status=400)
        except PermissionError as error:
            return Response({"detail": str(error)}, status=403)
        except LookupError as error:
            return Response({"detail": str(error)}, status=404)

    @staticmethod
    def _serialize(items, serializer, prices):
        data = {item.pk: serializer(item) for item in items}
        if prices is not None:
            for product in data.values():
                product["prices"] = []
            for price in prices.filter(product_id__in=data).order_by("pk"):
                data[price.product_id]["prices"].append({
                    "id": price.pk, "version": price.version, "unit_price": str(price.unit_price),
                })
        return data
