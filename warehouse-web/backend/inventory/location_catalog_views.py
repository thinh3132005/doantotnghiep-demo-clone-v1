"""Warehouse directory API and scoped lookup for operational forms."""

from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from access_audit.models import AuditEntry

from . import location_catalog as catalog
from .models import StockLocation, Store, StoreProfile
from .permissions import can_view_stock
from .transfer_permissions import allowed
from .warehouse_access import CATALOG_READ, has_action, warehouse_access


def _directory(kind, *, detail=False):
    if kind == "locations":
        payload = catalog.location_detail_data if detail else catalog.location_data
        return StockLocation.objects.select_related("store"), payload, "stock_location"
    if kind == "stores":
        payload = catalog.store_detail if detail else catalog.store_summary
        return Store.objects.select_related("stock_location", "profile"), payload, "store"
    raise ValidationError("Danh mục không hợp lệ.")


def _access(user, context=""):
    actions = catalog.grants(user)
    points = StockLocation.objects.filter(pk__in=catalog.assigned_points(user))
    if context == "stock":
        readable = [point.pk for point in points if can_view_stock(user, point)]
        if not readable:
            raise PermissionError("Không có quyền xem tồn tại điểm nào.")
        return actions, points.filter(pk__in=readable)
    if context == "replenishment":
        eligible = points.filter(is_active=True, is_central=False, store__isnull=False)
        readable = [point.pk for point in eligible if can_view_stock(user, point)]
        return actions, eligible.filter(pk__in=readable)
    if context == "transfer":
        source = StockLocation.objects.filter(is_central=True, is_active=True).first()
        if source is None or not allowed(user, "create", source):
            raise PermissionError("Không có quyền lập điều chuyển tại kho trung tâm.")
        from .warehouse_access import route_points
        return actions, (points | route_points(user, source)).filter(is_active=True, is_central=False, store__isnull=False)
    if context == "mapping":
        catalog.require(user, catalog.MAP)
        return actions, catalog.managed_points(user).filter(is_active=True, is_central=False, store__isnull=True)
    if context:
        raise ValidationError("Ngữ cảnh tra cứu không hợp lệ.")
    if has_action(user, CATALOG_READ):
        return actions, catalog.managed_points(user)
    if catalog.VIEW in actions:
        return actions, catalog.managed_points(user)
    access = warehouse_access(user)
    if access and not access.legacy and not actions:
        raise PermissionError("Không có quyền xem danh mục điểm tồn.")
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
    metadata = {
        field: catalog.read_text(data, field, maximum, optional=True)
        for field, maximum in (("contact_name", 255), ("contact_phone", 64)) if field in data
    }
    if "area_sqm" in data:
        area = data["area_sqm"]
        if isinstance(area, str):
            area = area.strip().replace(",", ".")
        try:
            if isinstance(area, bool):
                raise ValidationError("Diện tích phải là số.")
            metadata["area_sqm"] = StockLocation._meta.get_field("area_sqm").clean(
                None if area == "" else area, item,
            )
        except ValidationError as error:
            raise ValidationError("Diện tích phải lớn hơn 0, tối đa 10 chữ số phần nguyên và 2 chữ số thập phân.") from error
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
        return StockLocation.objects.create(code=code, name=name, address=address, is_central=central, **metadata)
    if central != item.is_central:
        raise ValidationError("Loại điểm tồn được xác định khi tạo.")
    if (code, name, address) != (item.code, item.name, item.address) or any(
        getattr(item, field) != value for field, value in metadata.items()
    ):
        catalog.require(user, catalog.EDIT, item)
    if active != item.is_active:
        catalog.require(user, catalog.STATUS, item)
        if not active and (reasons := catalog.deactivation_reasons(item)):
            raise catalog.CatalogConflict(reasons)
    item.code, item.name, item.address, item.is_active = code, name, address, active
    for field, value in metadata.items():
        setattr(item, field, value)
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
    creating = item is None
    if creating:
        item = Store.objects.create(code=code, stock_location=point)
    else:
        if code != item.code or "profile" in data:
            catalog.require(user, catalog.EDIT, points[original_id])
        item.code, item.stock_location = code, point
        item.save()
    if creating or "profile" in data:
        previous = None if creating else catalog.store_detail(item)["profile"]
        values = catalog.profile_values(data.get("profile"), previous)
        StoreProfile.objects.update_or_create(store=item, defaults=values)
        # Refresh the reverse one-to-one relation before computing the audit and revision.
        item = Store.objects.select_related("profile", "stock_location").get(pk=item.pk)
    return item


class LocationCatalogView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, kind, item_id=None):
        try:
            queryset, payload, target = _directory(kind, detail=item_id is not None)
            context = request.query_params.get("context", "")
            if context and (item_id is not None or kind != ("stores" if context == "replenishment" else "locations")):
                raise ValidationError("Ngữ cảnh tra cứu không phù hợp với danh mục này.")
            actions, points = _access(request.user, context)
            if context == "replenishment":
                payload = catalog.store_data
            queryset = queryset.filter(pk__in=points.values("pk")) if kind == "locations" else queryset.filter(
                stock_location_id__in=points.values("pk"),
            )
            if item_id is not None:
                item = queryset.filter(pk=item_id).first()
                if item is None:
                    return Response({"detail": "Hồ sơ không thuộc phạm vi xem."}, status=404)
                data = payload(item)
                managed = catalog.managed_points(request.user)
                audit_points = managed.values("pk")
                if not managed.filter(pk=_point(item).pk).exists():
                    for field in ("address", "contact_name", "contact_phone", "area_sqm", "profile"):
                        data.pop(field, None)
                    actions = actions - {catalog.EDIT, catalog.STATUS, catalog.MAP}
                history = AuditEntry.objects.filter(
                    action=f"inventory.location_catalog.{target}", target_kind=target, target_id=str(item_id),
                    location_id__in=audit_points,
                )
                if kind == "stores":
                    if "profile" not in data:
                        history = history.none()
                    # A remapping can refer to a point outside the reader's current scope.
                    history = history.filter(
                        Q(before_state={}) | Q(before_state__location__id__in=list(catalog.managed_points(request.user).values_list("pk", flat=True)))
                    )
                history = Paginator(history
                                    .select_related("actor").order_by("-occurred_at", "-id"), 20)
                page = history.get_page(request.query_params.get("history_page"))
                # Indicate existing mapping restrictions without changing the revision payload.
                mapping = {}
                if catalog.MAP in actions:
                    mapping["mapping_locked"] = catalog.has_history(item) or (
                        kind == "stores" and catalog.has_history(item.stock_location)
                    )
                if kind == "stores" and "profile" in data:
                    mapping["point_address"] = item.stock_location.address
                return Response({**data, **mapping, "revision": catalog.revision(data), "actions": sorted(actions),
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
            summary = {}
            if not context and request.query_params.get("summary") == "1":
                summary = {"summary": queryset.aggregate(
                    total=Count("pk"), active=Count("pk", filter=Q(**{f"{fields}is_active": True})),
                )}
            if state:
                queryset = queryset.filter(**{f"{fields}is_active": state == "active"})
            if point_type:
                queryset = queryset.filter(**{f"{fields}is_central": point_type == "central"})
            exact = queryset.filter(code__iexact=query).first() if query else None
            if query:
                match = Q(code__icontains=query) | Q(**{f"{fields}name__icontains": query})
                if kind == "stores" and not context:
                    match |= Q(profile__name__icontains=query)
                queryset = queryset.filter(match)
            paginator = Paginator(queryset.order_by("code", "id"), 20)
            page = paginator.get_page(request.query_params.get("page"))
            results = [payload(item) for item in page]
            exact_data = payload(exact) if exact else None
            if context in ("stock", "transfer"):
                for row in results + ([exact_data] if exact_data else []):
                    row.pop("address", None)
            elif kind == "locations" and not context:
                visible = results + ([exact_data] if exact_data else [])
                managed_ids = set(catalog.managed_points(request.user).filter(
                    pk__in=[row["id"] for row in visible],
                ).values_list("pk", flat=True))
                for row in visible:
                    if row["id"] not in managed_ids:
                        row.pop("address", None)
            return Response({"results": results, "exact": exact_data,
                             "count": paginator.count, "page": page.number, "pages": paginator.num_pages,
                             "actions": sorted(actions), **summary}, headers={"Cache-Control": "no-store"})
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
            queryset, payload, target = _directory(kind, detail=True)
            user = request.user
            actions = catalog.grants(user)
            needed = ({catalog.EDIT, catalog.STATUS} if kind == "locations" else {catalog.EDIT, catalog.MAP})
            if item_id is None:
                needed = {catalog.CREATE if kind == "locations" else catalog.MAP}
            if not actions & needed:
                raise PermissionError("Không có quyền ghi danh mục.")
            note = catalog.read_text(request.data, "reason", 2000, optional=True)
            with transaction.atomic():
                item = None
                before = {}
                if item_id is not None:
                    item = queryset.select_for_update(of=("self",)).filter(pk=item_id).first()
                    if item is None or not catalog.managed_points(user).filter(pk=_point(item).pk).exists():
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
                    catalog.audit(user, target, saved.pk, _point(saved), before, after,
                                  note or "Không có ghi chú từ người thao tác.")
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
