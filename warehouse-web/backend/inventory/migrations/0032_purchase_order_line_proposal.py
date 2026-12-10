import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('inventory', '0031_purchase_replenishment')]

    operations = [
        migrations.AddField(
            model_name='purchaseorderline',
            name='purchase_proposal',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name='purchase_order_lines', to='inventory.replenishmentproposal',
            ),
        ),
    ]
