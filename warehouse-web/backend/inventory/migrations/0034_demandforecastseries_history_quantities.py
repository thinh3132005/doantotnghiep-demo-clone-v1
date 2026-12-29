from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("inventory", "0033_stocklocation_is_active")]

    operations = [
        migrations.AddField(
            model_name="demandforecastseries",
            name="history_quantities",
            field=models.JSONField(default=list),
        ),
    ]
