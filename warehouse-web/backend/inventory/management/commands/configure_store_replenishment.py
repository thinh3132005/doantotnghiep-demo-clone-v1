from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from inventory.models import Store
from inventory.replenishment_preview import configure_store_replenishment
from sales.models import Product


class Command(BaseCommand):
    help = 'Record an effective-dated replenishment preview setting for a store and SKU.'

    def add_arguments(self, parser):
        parser.add_argument('--store', required=True)
        parser.add_argument('--sku', required=True)
        parser.add_argument('--effective-from', required=True, type=date.fromisoformat)
        parser.add_argument('--lead-time-days', required=True, type=int)
        parser.add_argument('--safety-stock', required=True, type=Decimal)
        parser.add_argument('--reason', required=True)

    def handle(self, *args, **options):
        try:
            store = Store.objects.select_related('stock_location').get(code__iexact=options['store'].strip())
            product = Product.objects.get(sku__iexact=options['sku'].strip())
            policy = configure_store_replenishment(
                store=store, product=product, effective_from=options['effective_from'],
                lead_time_days=options['lead_time_days'], safety_stock=options['safety_stock'], reason=options['reason'],
            )
        except (Store.DoesNotExist, Product.DoesNotExist) as error:
            raise CommandError('Retail store or SKU does not exist.') from error
        except ValidationError as error:
            raise CommandError(error.messages[0]) from error
        self.stdout.write(f'Store replenishment policy #{policy.pk} is recorded.')
