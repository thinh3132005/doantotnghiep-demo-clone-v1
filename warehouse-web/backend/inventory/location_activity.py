from django.core.exceptions import ValidationError
from django.db import connection


def require_active_locations(location_ids):
    """Lock deactivatable points for the current transaction."""
    ids = sorted(set(location_ids))
    if not ids:
        return
    if connection.vendor == "sqlite":
        # SQLite serializes writes for the whole database, without FOR KEY SHARE.
        from .models import StockLocation
        rows = list(StockLocation.objects.filter(pk__in=ids).values_list("code", "is_active"))
        if len(rows) != len(ids):
            raise ValidationError("Không tìm thấy điểm tồn.")
        for code, active in rows:
            if not active:
                raise ValidationError(f"Điểm tồn {code} đã ngừng hoạt động.")
        return
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT id, code, is_active FROM inventory_stocklocation "
            "WHERE id = ANY(%s) AND NOT is_central ORDER BY id FOR KEY SHARE",
            [ids],
        )
        points = cursor.fetchall()
        missing = set(ids) - {point_id for point_id, _, _ in points}
        if missing:
            # The database constraint guarantees the central point stays active.
            cursor.execute(
                "SELECT id FROM inventory_stocklocation WHERE id = ANY(%s) AND is_central",
                [sorted(missing)],
            )
            if len(cursor.fetchall()) != len(missing):
                raise ValidationError("Không tìm thấy điểm tồn.")
    for _, code, active in points:
        if not active:
            raise ValidationError(f"Điểm tồn {code} đã ngừng hoạt động.")
