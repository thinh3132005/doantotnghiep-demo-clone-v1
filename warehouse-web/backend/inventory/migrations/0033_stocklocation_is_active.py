from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("inventory", "0032_purchase_order_line_proposal")]

    operations = [
        migrations.AddField(
            model_name="stocklocation",
            name="is_active",
            field=models.BooleanField(default=True),
        ),
        migrations.AddConstraint(
            model_name="stocklocation",
            constraint=models.CheckConstraint(
                condition=models.Q(is_central=False) | models.Q(is_active=True),
                name="inventory_central_location_active",
            ),
        ),
    ]
