from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0014_purchasereceipt_purchasereceiptline_and_more"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="purchasereceiptline",
            name="inventory_receipt_order_line_unique",
        ),
    ]
