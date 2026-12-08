"""Preview QC retention only. Deletion is intentionally unavailable on localhost."""

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from inventory.evidence_retention import preview_eligible
from inventory.models import QCEvidence, QCEvidenceSettings


class Command(BaseCommand):
    help = 'Chỉ xem trước bằng chứng đủ thời hạn lưu sau đóng hồ sơ; không xóa tệp.'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='Không hỗ trợ; localhost chỉ xem trước.')

    def handle(self, *args, **options):
        if options['apply']:
            raise CommandError('Chế độ xóa bị vô hiệu hóa; localhost chỉ chạy xem trước (dry run).')
        rule = QCEvidenceSettings.objects.order_by('-id').first()
        if rule is None or not rule.retention_days:
            raise CommandError('Chưa cấu hình thời gian lưu bằng chứng QC.')
        now = timezone.now()
        count = sum(preview_eligible(item, rule, now) for item in QCEvidence.objects.exclude(file='').order_by('id'))
        try:
            self.stdout.write(f'{count} tệp QC đủ thời hạn lưu (dry run); không xóa tệp nào.')
        except UnicodeEncodeError:
            self.stdout.write(f'QC retention preview: {count} eligible files; no files deleted (dry run).')
