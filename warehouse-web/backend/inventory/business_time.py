"""Vietnam business calendar for Inventory; timestamps remain timezone-aware UTC."""

from zoneinfo import ZoneInfo

from django.utils import timezone


BUSINESS_TIMEZONE = 'Asia/Ho_Chi_Minh'


def business_date():
    return timezone.now().astimezone(ZoneInfo(BUSINESS_TIMEZONE)).date()
