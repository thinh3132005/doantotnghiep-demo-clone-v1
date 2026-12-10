from datetime import date

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from inventory.models import StockLocation
from inventory.purchase_replenishment import configure_purchase_policy
from sales.models import Product


class Command(BaseCommand):
    help = 'Record an effective-dated purchase replenishment policy for a central warehouse SKU.'

    def add_arguments(self, parser):
        parser.add_argument('--sku', required=True)
        parser.add_argument('--effective-from', required=True, type=date.fromisoformat)
        parser.add_argument('--lead-time-days', required=True, type=int)
        parser.add_argument('--minimum-order')
        parser.add_argument('--pack-multiple')
        parser.add_argument('--reason', required=True)

    def handle(self, *args, **options):
        try:
            source = StockLocation.objects.get(is_central=True)
            product = Product.objects.get(sku__iexact=options['sku'].strip())
            policy = configure_purchase_policy(
                source=source, product=product, effective_from=options['effective_from'],
                lead_time_days=options['lead_time_days'], minimum_order=options['minimum_order'],
                pack_multiple=options['pack_multiple'], reason=options['reason'],
            )
        except (StockLocation.DoesNotExist, Product.DoesNotExist) as error:
            raise CommandError('Central warehouse or SKU does not exist.') from error
        except ValidationError as error:
            raise CommandError(error.messages[0]) from error
        self.stdout.write(f'Purchase replenishment policy #{policy.pk} is recorded.')
