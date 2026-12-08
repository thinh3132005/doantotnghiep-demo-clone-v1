import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.db.models import F, Q


def clear_inferred_legacy_authors(apps, schema_editor):
    PriceVersion = apps.get_model("inventory", "SupplierPriceVersion")
    AuditEntry = apps.get_model("access_audit", "AuditEntry")
    alias = schema_editor.connection.alias
    legacy_prices = PriceVersion.objects.using(alias).filter(
        status="APPROVED",
        created_by_id=F("approved_by_id"),
        created_at=F("approved_at"),
        submitted_by_id=F("approved_by_id"),
        submitted_at=F("approved_at"),
    )
    for price in legacy_prices.only("pk").iterator():
        has_workflow_audit = AuditEntry.objects.using(alias).filter(
            target_kind="supplier_price_version",
            target_id=str(price.pk),
            action="inventory.supplier_price.approved",
        ).exists()
        if not has_workflow_audit:
            PriceVersion.objects.using(alias).filter(pk=price.pk).update(
                created_by=None,
                created_at=None,
                submitted_by=None,
                submitted_at=None,
            )


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0009_supplier_price_version_workflow"),
        ("access_audit", "0002_auditentry"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name="supplierpriceversion",
            name="created_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="created_supplier_price_versions",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name="supplierpriceversion",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True, blank=True, null=True),
        ),
        migrations.RemoveConstraint(
            model_name="supplierpriceversion",
            name="inventory_price_status_consistent",
        ),
        migrations.RunPython(clear_inferred_legacy_authors, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="supplierpriceversion",
            constraint=models.CheckConstraint(
                condition=(
                    Q(
                        status="DRAFT",
                        submitted_by__isnull=True,
                        submitted_at__isnull=True,
                        approved_by__isnull=True,
                        approved_at__isnull=True,
                    )
                    | Q(
                        status="SUBMITTED",
                        submitted_by__isnull=False,
                        submitted_at__isnull=False,
                        approved_by__isnull=True,
                        approved_at__isnull=True,
                    )
                    | (
                        Q(
                            status="APPROVED",
                            approved_by__isnull=False,
                            approved_at__isnull=False,
                        )
                        & (
                            Q(submitted_by__isnull=True, submitted_at__isnull=True)
                            | Q(submitted_by__isnull=False, submitted_at__isnull=False)
                        )
                    )
                ),
                name="inventory_price_status_consistent",
            ),
        ),
    ]
