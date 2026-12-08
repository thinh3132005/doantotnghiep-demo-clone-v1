import json
from datetime import date
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from inventory.counter_demand import import_counter_demand


class Command(BaseCommand):
    help = 'Import a complete, verified Sales extract for the existing 28-day warehouse forecast.'

    def add_arguments(self, parser):
        parser.add_argument('file', type=Path)

    def handle(self, *args, **options):
        try:
            with options['file'].open(encoding='utf-8-sig') as stream:
                data = json.load(stream)
            run, created = import_counter_demand(
                cutoff=date.fromisoformat(data['cutoff']), covered_from=date.fromisoformat(data['covered_from']),
                covered_through=date.fromisoformat(data['covered_through']), snapshot_version=data['snapshot_version'],
                pairs=[(row['sku'], row['store_code']) for row in data['pairs']], rows=data['rows'],
            )
        except (KeyError, OSError, TypeError, ValueError, ValidationError) as error:
            raise CommandError(str(error)) from error
        self.stdout.write(f'Forecast #{run.pk}: {"saved" if created else "already saved"}')
