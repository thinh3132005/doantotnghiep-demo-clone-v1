import re
from decimal import Decimal
from unicodedata import normalize

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models import Func, Value
from django.db.models.functions import Lower
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from access_audit.models import AuditEntry
from sales.models import Product, UnitOfMeasure
from sales.quantities import validate_positive_base_quantity

from .location_catalog import read_text
from .product_catalog import product_payload, unit_payload
from .registration_policy import REGISTER, allowed, enabled


class Duplicate(Exception):
    pass


class UnitConflict(Exception):
    pass


def unit_name(text):
    return normalize("NFC", " ".join(text.split()))


def unit_key(text):
    return normalize("NFC", unit_name(text).lower())


def resolve_unit(data, actor):
    if "base_unit_id" in data:
        pk = data["base_unit_id"]
        if type(pk) is not int or not 0 < pk < 2**63:
            raise ValidationError("Chọn đơn vị cơ sở trong danh mục.")
        base = UnitOfMeasure.objects.filter(pk=pk).first()
        if not base:
            raise ValidationError("Không tìm thấy đơn vị cơ sở.")
        return base

    name = unit_name(read_text(data, "base_unit_name", 255))
    key = unit_key(name)
    # The only permitted local writer is locked by user ID until commit.
    matches = [u for u in UnitOfMeasure.objects.only("id", "name", "code").iterator()
               if unit_key(u.name) == key]
    if len(matches) > 1:
        raise UnitConflict("Có nhiều đơn vị trùng tên. Chọn đúng mã trong danh sách.")
    if matches:
        return matches[0]
    code = normalize("NFC", name.upper())
    if len(code) > 64:
        raise ValidationError("Tên đơn vị mới quá dài để tạo mã (tối đa 64 ký tự).")
    if UnitOfMeasure.objects.alias(key=Lower(Func("code", function="NORMALIZE"))).filter(
            key=Lower(Value(code))).exists():
        raise UnitConflict("Mã đơn vị đã gắn với tên khác. Chọn đơn vị có sẵn hoặc nhập tên khác.")
    base = UnitOfMeasure.objects.create(code=code, name=name)
    AuditEntry.objects.create(actor=actor, action=REGISTER, target_kind="units", target_id=str(base.pk),
                              before_state={}, after_state=unit_payload(base), reason="Đăng ký cùng SKU.")
    return base


def create_item(kind, data, actor):
    unit = kind == "units"
    fields = {"code", "name"} if unit else {"code", "name", "base_unit_id", "quantity_step"}
    if not unit and isinstance(data, dict) and "base_unit_name" in data:
        fields = (fields - {"base_unit_id"}) | {"base_unit_name"}
    if not isinstance(data, dict) or set(data) != fields:
        raise ValidationError("Kiểm tra các trường đăng ký.")
    code = normalize("NFC", read_text(data, "code", 64 if unit else 128))
    name = normalize("NFC", read_text(data, "name", 255))
    model, field = (UnitOfMeasure, "code") if unit else (Product, "sku")
    # Canonical writes use NFC. Lower(code/sku) unique constraints arbitrate concurrent inserts.
    existing = model.objects.alias(key=Lower(Func(field, function="NORMALIZE")))
    if existing.filter(key=Lower(Value(code))).exists():
        raise Duplicate
    if unit:
        return unit_payload(UnitOfMeasure.objects.create(code=code, name=name))
    raw = read_text(data, "quantity_step", 32).replace(",", ".")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,6})?", raw):
        raise ValidationError("Nhập bước số lượng dương với tối đa 6 chữ số thập phân.")
    try:
        step = validate_positive_base_quantity(Decimal(raw))
    except ValidationError:
        raise ValidationError("Bước số lượng phải dương và có tối đa 12 chữ số phần nguyên.")
    base = resolve_unit(data, actor)
    return product_payload(Product.objects.create(sku=code, name=name, base_unit=base, quantity_step=step))


class RegisterCatalogItem(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]
    http_method_names = ["post", "options"]

    def post(self, request, kind):
        if kind not in {"products", "units"} or not enabled():
            return Response(status=404)
        try:
            with transaction.atomic():
                with connection.cursor() as cur:
                    cur.execute("SELECT current_database(), current_user, inet_server_port(), "
                                "current_schema(), rolsuper OR rolcreatedb OR rolcreaterole "
                                "FROM pg_roles WHERE rolname=current_user")
                    cfg = connection.settings_dict
                    if cur.fetchone() != (cfg["NAME"], cfg["USER"], 5432, "public", False):
                        return Response(status=403)
                actor = get_user_model().objects.select_for_update().get(pk=request.user.pk)
                if not allowed(actor):
                    return Response({"detail": "Bạn chưa được cấp quyền đăng ký danh mục."}, status=403)
                result = create_item(kind, request.data, actor)
                AuditEntry.objects.create(actor=actor, action=REGISTER, target_kind=kind,
                                          target_id=str(result["id"]), before_state={}, after_state=result,
                                          reason="Đăng ký từ Danh mục Kho.")
            return Response(result, status=201)
        except ValidationError as error:
            return Response({"detail": error.messages[0]}, status=400)
        except UnitConflict as error:
            return Response({"detail": str(error)}, status=409)
        except (Duplicate, IntegrityError) as error:
            if isinstance(error, IntegrityError) and getattr(getattr(error.__cause__, "diag", None),
                    "constraint_name", None) not in {"sales_product_sku_ci_unique", "sales_unit_code_ci_unique"}:
                raise
            return Response({"detail": "Mã đã tồn tại. Tra cứu để dùng lại hồ sơ."}, status=409)
