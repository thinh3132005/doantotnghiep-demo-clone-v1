import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0008_supplier_address_supplier_contact_name_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="supplierpriceversion",
            name="status",
            field=models.CharField(
                choices=[("DRAFT", "Bản nháp"), ("SUBMITTED", "Chờ duyệt"), ("APPROVED", "Đã duyệt")],
                default="APPROVED",
                max_length=16,
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="supplierpriceversion",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True, blank=True, null=True),
        ),
        migrations.AddField(
            model_name="supplierpriceversion",
            name="created_by",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="created_supplier_price_versions",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="supplierpriceversion",
            name="submitted_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="submitted_supplier_price_versions",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="supplierpriceversion",
            name="submitted_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="supplierpriceversion",
            name="approved_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="approved_supplier_price_versions",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name="supplierpriceversion",
            name="approved_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="supplierpriceversion",
            name="status",
            field=models.CharField(
                choices=[("DRAFT", "Bản nháp"), ("SUBMITTED", "Chờ duyệt"), ("APPROVED", "Đã duyệt")],
                default="DRAFT",
                max_length=16,
            ),
        ),
        migrations.AddConstraint(
            model_name="supplierpriceversion",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ("DRAFT", "SUBMITTED", "APPROVED"))),
                name="inventory_price_known_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="supplierpriceversion",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(
                        ("approved_at__isnull", True),
                        ("approved_by__isnull", True),
                        ("status", "DRAFT"),
                        ("submitted_at__isnull", True),
                        ("submitted_by__isnull", True),
                    )
                    | models.Q(
                        ("approved_at__isnull", True),
                        ("approved_by__isnull", True),
                        ("status", "SUBMITTED"),
                        ("submitted_at__isnull", False),
                        ("submitted_by__isnull", False),
                    )
                    | (
                        models.Q(
                            ("approved_at__isnull", False),
                            ("approved_by__isnull", False),
                            ("status", "APPROVED"),
                        )
                        & (
                            models.Q(
                                ("submitted_at__isnull", True),
                                ("submitted_by__isnull", True),
                            )
                            | models.Q(
                                ("submitted_at__isnull", False),
                                ("submitted_by__isnull", False),
                            )
                        )
                    )
                ),
                name="inventory_price_status_consistent",
            ),
        ),
    ]
