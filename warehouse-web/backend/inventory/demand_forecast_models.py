from django.db import models


class DemandForecastRun(models.Model):
    fingerprint = models.CharField(max_length=64, unique=True)
    source = models.CharField(max_length=128)
    source_version = models.CharField(max_length=128)
    source_kind = models.CharField(max_length=32)
    model_version = models.CharField(max_length=64)
    cutoff = models.DateField()
    history_start = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)


class DemandForecastSeries(models.Model):
    class Quality(models.TextChoices):
        READY = 'READY', 'Có dự báo'
        INSUFFICIENT_HISTORY = 'INSUFFICIENT_RECENT_HISTORY', 'Thiếu lịch sử gần đây'

    run = models.ForeignKey(DemandForecastRun, on_delete=models.PROTECT, related_name='series')
    store = models.ForeignKey('inventory.Store', on_delete=models.PROTECT)
    location = models.ForeignKey('inventory.StockLocation', on_delete=models.PROTECT)
    product = models.ForeignKey('sales.Product', on_delete=models.PROTECT)
    quality = models.CharField(max_length=32, choices=Quality.choices)
    quantities = models.JSONField(default=list)
    history_quantities = models.JSONField(default=list)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['run', 'store', 'product'], name='forecast_run_store_sku_unique')]
