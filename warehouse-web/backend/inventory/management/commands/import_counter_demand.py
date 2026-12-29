import json
from datetime import date
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from inventory.counter_demand import import_counter_demand


def unique_fields(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValidationError('Trùng tên trường trong JSON.')
        result[key] = value
    return result


def validate_export(data):
    """Trusted operator file only. Do not infer coverage from invoices."""
    if (not isinstance(data, dict) or data.get('contract_version') != 'warehouse-counter-demand/1'
            or data.get('business_timezone') != 'Asia/Ho_Chi_Minh'
            or data.get('cutoff') != data.get('covered_through')
            or not all(isinstance(data.get(k), list) for k in ('coverage', 'pairs', 'rows'))):
        raise ValidationError('Thiếu hợp đồng xác nhận ngày kinh doanh POS đã chốt.')
    fields = {
        'pairs': {'sku', 'store_code'},
        'coverage': {'sku', 'store_code', 'location', 'source', 'complete', 'from', 'through', 'unit', 'quantity_step'},
        'rows': {'kind', 'status', 'sale_ref', 'line_ref', 'sku', 'store_code', 'completed_at', 'quantity'},
    }
    if set(data) != {'contract_version', 'business_timezone', 'cutoff', 'snapshot_version',
                     'covered_from', 'covered_through', *fields}:
        raise ValidationError('Thiếu hoặc thừa trường trong bản xuất.')
    for name, keys in fields.items():
        if any(not isinstance(row, dict) or set(row) != keys for row in data[name]):
            raise ValidationError('Thiếu hoặc thừa trường dữ liệu POS.')
    seen = set()
    for row in data['rows']:
        if (row.get('kind') != 'sale' or row.get('status') != 'COMPLETED'
                or not isinstance(row.get('completed_at'), str) or 'T' not in row['completed_at']):
            raise ValidationError('Chỉ nhập dòng bán hoàn tất có thời điểm xác nhận.')
        if not all(isinstance(row[key], str) for key in ('sale_ref', 'line_ref')):
            raise ValidationError('Mã giao dịch và mã dòng bán phải là chuỗi.')
        key = (row['sale_ref'].strip(), row['line_ref'].strip())
        if key in seen:
            raise ValidationError('Trùng mã dòng bán trong tệp.')
        seen.add(key)


class Command(BaseCommand):
    help = 'Import a complete, verified Sales extract for the existing 28-day warehouse forecast.'

    def add_arguments(self, parser):
        parser.add_argument('file', type=Path)

    def handle(self, *args, **options):
        try:
            with options['file'].open(encoding='utf-8-sig') as stream:
                data = json.load(stream, object_pairs_hook=unique_fields)
            validate_export(data)
            run, created = import_counter_demand(
                cutoff=date.fromisoformat(data['cutoff']), covered_from=date.fromisoformat(data['covered_from']),
                covered_through=date.fromisoformat(data['covered_through']), snapshot_version=data['snapshot_version'],
                pairs=[(row['sku'], row['store_code']) for row in data['pairs']], rows=data['rows'], coverage=data['coverage'],
            )
        except (KeyError, OSError, TypeError, ValueError, ValidationError) as error:
            raise CommandError(str(error)) from error
        self.stdout.write(f'Forecast #{run.pk}: {"saved" if created else "already saved"}')
