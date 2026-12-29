import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("inventory", "0036_purchase_order_closure")]

    operations = [
        migrations.CreateModel(
            name="StoreProfile",
            fields=[
                ("store", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, primary_key=True,
                                               related_name="profile", serialize=False, to="inventory.store")),
                ("name", models.CharField(max_length=255)),
                ("address", models.CharField(blank=True, max_length=4000)),
                ("contact_name", models.CharField(blank=True, max_length=255)),
                ("contact_phone", models.CharField(blank=True, max_length=64)),
            ],
        ),
    ]
