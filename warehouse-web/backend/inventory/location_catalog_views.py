"""Warehouse directory API and scoped lookup for operational forms."""

from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from access_audit.models import AuditEntry

from . import location_catalog as catalog
from .models import StockLocation, Store
from .permissions import can_view_stock
from .transfer_permissions import allowed


def _directory(kind):
    if kind == "locations":
        return StockLocation.objects.select_related("store"), catalog.location_data, "stock_location"
    if kind == "stores":
        return Store.objects.select_related("stock_location"), catalog.store_data, "store"
    raise ValidationError("Danh mục không hợp lệ.")


def _access(user, context=""):
    actions = catalog.grants(user)
    points = StockLocation.objects.filter(pk__in=catalog.assigned_points(user))
    if context == "transfer":
        source = StockLocation.objects.filter(is_central=True, is_active=True).first()
        if source is None or not allowed(user, "create", source):
            raise PermissionError("Không có quyền lập điều chuyển tại kho trung tâm.")
        return actions, points.filter(is_active=True, is_central=False, store__isnull=False)
    if context == "mapping":
        catalog.require(user, catalog.MAP)
        return actions, points.filter(is_active=True, is_central=False, store__isnull=True)
    if context:
        raise ValidationError("Ngữ cảnh tra cứu không hợp lệ.")
    if catalog.VIEW in actions:
        return actions, points
    readable = [point.pk for point in points if can_view_stock(user, point)]
    if not readable and not actions:
        raise PermissionError("Không có quyền xem danh mục điểm tồn.")
    return actions, points.filter(pk__in=readable)


def _point(item):
    return item.stock_location if isinstance(item, Store) else item


def _code(data, queryset, existing):
    code = catalog.read_text(data, "code", 128)
    if queryset.filter(code__iexact=code).exclude(pk=existing.pk if existing else None).exists():
        raise catalog.CatalogConflict("Mã đã tồn tại trong danh mục.")
    if existing and code != existing.code and (
        catalog.has_history(existing) or (
            isinstance(existing, StockLocation) and (existing.is_central or hasattr(existing, "store"))
        )
    ):
        raise catalog.CatalogConflict("Mã đã được dùng trong nghiệp vụ hoặc ánh xạ tích hợp.")
    return code


def _save_location(user, data, item):
    code = _code(data, StockLocation.objects, item)
    name = catalog.read_text(data, "name", 255)
    address = catalog.read_text(data, "address", 4000, optional=True)
    central = data.get("is_central", item.is_central if item else False)
    active = data.get("is_active", item.is_active if item else True)
    if type(central) is not bool or type(active) is not bool:
        raise ValidationError("Loại hoặc trạng thái điểm tồn không hợp lệ.")
    if item is None:
        catalog.require(user, catalog.CREATE)
        if not active:
            raise ValidationError("Điểm tồn mới phải ở trạng thái hoạt động.")
        if central and StockLocation.objects.filter(is_central=True).exists():
            raise catalog.CatalogConflict("Đã có kho trung tâm.")
        return StockLocation.objects.create(code=code, name=name, address=address, is_central=central)
    if central != item.is_central:
        raise ValidationError("Loại điểm tồn được xác định khi tạo.")
    if (code, name, address) != (item.code, item.name, item.address):
        catalog.require(user, catalog.EDIT, item)
    if active != item.is_active:
        catalog.require(user, catalog.STATUS, item)
        if not active and (reasons := catalog.deactivation_reasons(item)):
            raise catalog.CatalogConflict(reasons)
    item.code, item.name, item.address, item.is_active = code, name, address, active
    item.save()
    return item


def _save_store(user, data, item, points):
    code = _code(data, Store.objects, item)
    original_id = item.stock_location_id if item else None
    point_id = data.get("location_id", original_id)
    if type(point_id) is not int or not 0 < point_id < 2**63:
        raise ValidationError("Cần chọn điểm tồn thuộc phạm vi.")
    if points is None:
        points = {point.pk: point for point in StockLocation.objects.select_for_update(of=("self",))
                  .filter(pk=point_id).select_related("store")}
    point = points.get(point_id)
    if point is None:
        raise ValidationError("Điểm tồn không hợp lệ.")
    if point_id != original_id:
        catalog.require(user, catalog.MAP, point, *([points[original_id]] if original_id else []))
        if point.is_central or not point.is_active:
            raise ValidationError("Cửa hàng cần điểm tồn đang hoạt động ngoài kho trung tâm.")
        if hasattr(point, "store"):
            raise catalog.CatalogConflict("Điểm tồn đã được ánh xạ.")
        if catalog.has_history(point) or (item and (
            catalog.has_history(item) or catalog.has_history(points[original_id])
        )):
            raise catalog.CatalogConflict("Điểm tồn hoặc cửa hàng đã có tham chiếu nghiệp vụ.")
    if item is None:
        return Store.objects.create(code=code, stock_location=point)
    if code != item.code:
        catalog.require(user, catalog.EDIT, points[original_id])
    item.code, item.stock_location = code, point
    item.save()
    return item


class LocationCatalogView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, kind, item_id=None):
        try:
            queryset, payload, target = _directory(kind)
            context = request.query_params.get("context", "")
            if context and (kind != "locations" or item_id is not None):
                raise ValidationError("Ngữ cảnh này dành cho danh sách điểm tồn.")
            actions, points = _access(request.user, context)
            queryset = queryset.filter(pk__in=points.values("pk")) if kind == "locations" else queryset.filter(
                stock_location_id__in=points.values("pk"),
            )
            if item_id is not None:
                item = queryset.filter(pk=item_id).first()
                if item is None:
                    return Response({"detail": "Hồ sơ không thuộc phạm vi xem."}, status=404)
                data = payload(item)
                history = AuditEntry.objects.filter(
                    action=f"inventory.location_catalog.{target}", target_kind=target, target_id=str(item_id),
                    location_id__in=points.values("pk"),
                )
                if kind == "stores":
                    # A remapping can refer to a point outside the reader's current scope.
                    history = history.filter(
                        Q(before_state={}) | Q(before_state__location__id__in=list(points.values_list("pk", flat=True)))
                    )
                history = Paginator(history
                                    .select_related("actor").order_by("-occurred_at", "-id"), 20)
                page = history.get_page(request.query_params.get("history_page"))
                return Response({**data, "revision": catalog.revision(data), "actions": sorted(actions),
                                 "history": [{"id": row.pk, "actor": row.actor.get_username() if row.actor else row.system_actor,
                                              "at": row.occurred_at, "reason": row.reason,
                                              "before": row.before_state, "after": row.after_state} for row in page],
                                 "history_page": page.number, "history_pages": history.num_pages},
                                headers={"Cache-Control": "no-store"})
            query = catalog.read_text({"q": request.query_params.get("q", "")}, "q", 255, optional=True)
            state = request.query_params.get("status", "")
            point_type = request.query_params.get("type", "")
            if state not in ("", "active", "inactive") or point_type not in ("", "central", "other"):
                raise ValidationError("Bộ lọc không hợp lệ.")
            fields = "" if kind == "locations" else "stock_location__"
            if state:
                queryset = queryset.filter(**{f"{fields}is_active": state == "active"})
            if point_type:
                queryset = queryset.filter(**{f"{fields}is_central": point_type == "central"})
            exact = queryset.filter(code__iexact=query).first() if query else None
            if query:
                queryset = queryset.filter(Q(code__icontains=query) | Q(**{f"{fields}name__icontains": query}))
            paginator = Paginator(queryset.order_by("code", "id"), 20)
            page = paginator.get_page(request.query_params.get("page"))
            return Response({"results": [payload(item) for item in page], "exact": payload(exact) if exact else None,
                             "count": paginator.count, "page": page.number, "pages": paginator.num_pages,
                             "actions": sorted(actions)}, headers={"Cache-Control": "no-store"})
        except PermissionError as error:
            return Response({"detail": str(error)}, status=403)
        except ValidationError as error:
            return Response({"detail": error.messages[0]}, status=400)

    def post(self, request, kind):
        return self._write(request, kind)

    def put(self, request, kind, item_id):
        return self._write(request, kind, item_id)

    def _write(self, request, kind, item_id=None):
        if not isinstance(request.data, dict):
            return Response({"detail": "Dữ liệu không hợp lệ."}, status=400)
        try:
            queryset, payload, target = _directory(kind)
            user = request.user
            actions = catalog.grants(user)
            needed = ({catalog.EDIT, catalog.STATUS} if kind == "locations" else {catalog.EDIT, catalog.MAP})
            if item_id is None:
                needed = {catalog.CREATE if kind == "locations" else catalog.MAP}
            if not actions & needed:
                raise PermissionError("Không có quyền ghi danh mục.")
            reason = catalog.read_text(request.data, "reason", 2000)
            with transaction.atomic():
                item = None
                before = {}
                if item_id is not None:
                    item = queryset.select_for_update(of=("self",)).filter(pk=item_id).first()
                    if item is None or not catalog.assigned_points(user).filter(location_id=_point(item).pk).exists():
                        return Response({"detail": "Hồ sơ không thuộc phạm vi."}, status=404)
                    if kind == "stores":
                        # Lock both mapping endpoints in the same order before reading the revision.
                        new_point = request.data.get("location_id", item.stock_location_id)
                        if type(new_point) is not int or not 0 < new_point < 2**63:
                            raise ValidationError("Cần chọn điểm tồn thuộc phạm vi.")
                        locked_points = {p.pk: p for p in StockLocation.objects.select_for_update(of=("self",))
                                         .filter(pk__in=[item.stock_location_id, new_point])
                                         .select_related("store").order_by("pk")}
                        item.stock_location = locked_points[item.stock_location_id]
                    before = payload(item)
                    if request.headers.get("If-Match") != catalog.revision(before):
                        return Response({"detail": "Hồ sơ đã thay đổi. Tải lại trước khi lưu."}, status=412)
                saved = (_save_location(user, request.data, item) if kind == "locations" else
                         _save_store(user, request.data, item, locked_points if item else None))
                after = payload(saved)
                if after != before:
                    catalog.audit(user, target, saved.pk, _point(saved), before, after, reason)
            return Response({**after, "revision": catalog.revision(after)}, status=200 if item_id else 201)
        except PermissionError as error:
            return Response({"detail": str(error)}, status=403)
        except catalog.CatalogConflict as error:
            return Response({"detail": " ".join(error.messages), "reasons": error.messages}, status=409)
        except IntegrityError as error:
            constraint = getattr(getattr(error.__cause__, "diag", None), "constraint_name", "")
            if constraint not in {"inventory_location_code_ci_unique", "inventory_store_code_ci_unique",
                                  "inventory_single_central_location", "inventory_store_stock_location_id_key"}:
                raise
            return Response({"detail": "Trùng mã, kho trung tâm hoặc ánh xạ điểm tồn."}, status=409)
        except ValidationError as error:
            return Response({"detail": " ".join(error.messages)}, status=400)
