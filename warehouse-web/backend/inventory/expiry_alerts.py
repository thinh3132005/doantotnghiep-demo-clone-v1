"""Computed expiry alerts; reading alerts never writes stock or ledger entries."""

from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from access_audit.models import AuditEntry
from .models import ExpiryAlertPolicy, StockLocation, StockPosition
from .permissions import can_view_stock
from .qc import CONFIGURE, QC_TIMEZONE, _central, _group_code, _require, effective_policy, has_qc_action


LEVELS = ('NORMAL', 'WARNING', 'URGENT', 'TODAY', 'EXPIRED')
DEFAULT_WARNING_DAYS = 30
DEFAULT_URGENT_DAYS = 7


def business_date():
    return timezone.now().astimezone(ZoneInfo(QC_TIMEZONE)).date()


def alert_level(days, warning=DEFAULT_WARNING_DAYS, urgent=DEFAULT_URGENT_DAYS):
    if days < 0:
        return 'EXPIRED'
    if days == 0:
        return 'TODAY'
    if days <= urgent:
        return 'URGENT'
    if days <= warning:
        return 'WARNING'
    return 'NORMAL'


def thresholds(product):
    policy = ExpiryAlertPolicy.objects.filter(product=product).order_by('-pk').first()
    group = _group_code(product)
    if policy is None and group:
        policy = ExpiryAlertPolicy.objects.filter(product__isnull=True, group_code__iexact=group).order_by('-pk').first()
    return (policy.warning_days, policy.urgent_days, policy.pk) if policy else (DEFAULT_WARNING_DAYS, DEFAULT_URGENT_DAYS, None)


@transaction.atomic
def configure_alerts(*, actor, sku='', group_code='', warning_days, urgent_days):
    from sales.models import Product

    location = _central()
    _require(actor, CONFIGURE, location)
    if not isinstance(sku, str) or not isinstance(group_code, str) or bool(sku.strip()) == bool(group_code.strip()):
        raise ValidationError('Chọn đúng một SKU hoặc nhóm hàng chuẩn.')
    sku, group_code = sku.strip(), group_code.strip()
    product = Product.objects.filter(sku__iexact=sku).first() if sku else None
    if sku and product is None:
        raise ValidationError('SKU không tồn tại trong danh mục Bán hàng.')
    if group_code:
        # Only accept canonical Sales groups. Do not create a Warehouse catalog.
        if len(group_code) > 128 or not any(_group_code(item).casefold() == group_code.casefold() for item in Product.objects.all()):
            raise ValidationError('Nhóm hàng chuẩn từ Bán hàng chưa sẵn sàng.')
    if type(warning_days) is not int or type(urgent_days) is not int or not 0 < urgent_days < warning_days <= 2147483647:
        raise ValidationError('Cần 0 < ngưỡng khẩn < ngưỡng sắp hết hạn.')
    StockLocation.objects.select_for_update().get(pk=location.pk)
    scope = {'product': product} if product else {'product__isnull': True, 'group_code__iexact': group_code}
    previous = ExpiryAlertPolicy.objects.filter(**scope).order_by('-pk').first()
    item = ExpiryAlertPolicy.objects.create(product=product, group_code=group_code,
                                          warning_days=warning_days, urgent_days=urgent_days, created_by=actor)
    AuditEntry.objects.create(actor=actor, action='inventory.expiry_alert.configured',
                              target_kind='ExpiryAlertPolicy', target_id=str(item.pk), location=location,
                              before_state={'policy_id': previous.pk if previous else None,
                                            'warning_days': previous.warning_days if previous else DEFAULT_WARNING_DAYS,
                                            'urgent_days': previous.urgent_days if previous else DEFAULT_URGENT_DAYS},
                              after_state={'sku': sku, 'group_code': group_code, 'warning_days': warning_days,
                                     'urgent_days': urgent_days, 'policy_id': item.pk},
                              reason='Cấu hình ngưỡng cảnh báo hạn dùng, tách biệt QC đầu vào.')
    return item


class ExpiryAlertView(APIView):
    stock_permission = staticmethod(can_view_stock)
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        locations = [item for item in StockLocation.objects.all().order_by('code') if self.stock_permission(request.user, item)]
        central = StockLocation.objects.filter(is_central=True).first()
        can_configure = bool(central and has_qc_action(request.user, CONFIGURE, central))
        if not locations and not can_configure:
            return Response({'detail': 'Không có quyền xem tồn tại điểm nào.'}, status=403)
        code = request.query_params.get('location', '').strip()
        level = request.query_params.get('level', '').strip()
        if level and level not in LEVELS:
            return Response({'detail': 'Mức cảnh báo không hợp lệ.'}, status=400)
        if code and not any(item.code.casefold() == code.casefold() for item in locations):
            return Response({'detail': 'Không có quyền xem điểm tồn này.'}, status=403)
        positions = StockPosition.objects.filter(location__in=locations, physical__gt=0,
                                                  lot__expires_on__isnull=False)
        if code:
            positions = positions.filter(location__code__iexact=code)
        sku = request.query_params.get('sku', '').strip()
        if sku:
            positions = positions.filter(lot__product__sku__iexact=sku)
        query = request.query_params.get('q', '').strip()
        if len(query) > 255:
            return Response({'detail': 'Từ khóa tối đa 255 ký tự.'}, status=400)
        if query:
            positions = positions.filter(Q(lot__product__sku__icontains=query) | Q(lot__product__name__icontains=query)
                                         | Q(lot__supplier_lot_code__icontains=query))
        today = business_date()
        results = []
        for position in positions.select_related('location', 'lot__product').order_by('lot__expires_on', 'pk'):
            lot = position.lot
            qc_policy = effective_policy(lot.product, on_date=today)
            if qc_policy and qc_policy.product_id == lot.product_id and qc_policy.expiry_mode == 'NOT_APPLICABLE':
                continue
            warning, urgent, policy_id = thresholds(lot.product)
            days = (lot.expires_on - today).days
            severity = alert_level(days, warning, urgent)
            if level and severity != level:
                continue
            results.append({'lot_id': lot.pk, 'supplier_lot_code': lot.supplier_lot_code,
                            'sku': lot.product.sku, 'product_name': lot.product.name,
                            'location_code': position.location.code, 'location_name': position.location.name,
                            'expires_on': lot.expires_on.isoformat(), 'remaining_days': days, 'level': severity,
                            'physical': str(position.physical), 'reserved': str(position.reserved),
                            'quarantined': str(position.quarantined), 'available': str(position.available),
                            'sellable_available': str(position.available if days >= 0 else 0),
                            'warning_days': warning, 'urgent_days': urgent, 'policy_id': policy_id})
        try:
            page = int(request.query_params.get('page', '1'))
            if page < 1 or page > max(1, (len(results) + 49) // 50):
                raise ValueError
        except ValueError:
            return Response({'detail': 'Trang không hợp lệ.'}, status=400)
        return Response({'business_date': today.isoformat(), 'timezone': QC_TIMEZONE,
                         'defaults': {'warning_days': DEFAULT_WARNING_DAYS, 'urgent_days': DEFAULT_URGENT_DAYS},
                         'locations': [{'code': item.code, 'name': item.name} for item in locations],
                         'can_configure': can_configure, 'count': len(results), 'page': page,
                         'pages': max(1, (len(results) + 49) // 50), 'results': results[(page-1)*50:page*50]},
                        headers={'Cache-Control': 'no-store'})

    def post(self, request):
        try:
            item = configure_alerts(actor=request.user, sku=request.data.get('sku', ''),
                                    group_code=request.data.get('group_code', ''),
                                    warning_days=request.data.get('warning_days'), urgent_days=request.data.get('urgent_days'))
        except PermissionError as error:
            return Response({'detail': str(error)}, status=403)
        except ValidationError as error:
            return Response({'detail': '; '.join(error.messages)}, status=400)
        return Response({'id': item.pk}, status=201)
